from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Integer, func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from backend.app.database import get_db
from backend.app.config import settings
from backend.app.models.knowledge import KnowledgeEntry
from backend.app.models.memory import LearningSignal
from backend.app.models.memory import Memory
from backend.app.models.adaptive import EvaluationDataset, EvaluationRun, ImprovementProposal, ImprovementProposalEvent, RetrievalStrategyVersion, UserRetrievalStrategy
from backend.app.models.learning import LearningLesson, LearningPath
from backend.app.models.planning import Goal
from backend.app.models.user import User
from backend.app.schemas.learning import (
    LearningLessonCreate,
    LearningLessonPatch,
    LearningLessonResponse,
    LearningPathCreate,
    LearningPathPatch,
    LearningPathResponse,
    LearningStatus,
    LearningFeedbackCreate,
    LearningSignalResponse,
)
from backend.app.schemas.adaptive import (
    EvaluationDatasetCreate,
    EvaluationDatasetResponse,
    EvaluationRunCreate,
    EvaluationRunResponse,
    ImprovementProposalCreate,
    ImprovementProposalDecision,
    ImprovementProposalResponse,
    RetrievalStrategyResponse,
    RetrievalStrategyRollback,
    RetrievalStrategyVersionResponse,
)
from backend.app.security import get_current_user
from backend.app.services.activity import record_activity
from backend.app.services.learning_signals import record_learning_signal
from backend.app.services.memory_evaluation import RetrievalCase, assess_retrieval_evidence, evaluate_retrieval
from backend.app.services.memory_retrieval import RetrievalWeights, active_retrieval_strategy, baseline_weights_for_mode
from backend.app.services.ai_providers import ProviderUnavailable, configured_embedding_provider
from backend.app.services.ai_gateway import metered_embedding_provider

router = APIRouter(prefix="/learning", tags=["Learning"])


@router.get("/retrieval-strategy", response_model=RetrievalStrategyResponse)
def get_active_retrieval_strategy(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        version_id, weights, mode = active_retrieval_strategy(db, user_id=current_user.id)
    except (SQLAlchemyError, ValueError):
        raise HTTPException(status_code=503, detail="Retrieval strategy is temporarily unavailable") from None
    if weights is None:
        weights = baseline_weights_for_mode(mode)
    version = db.scalar(select(RetrievalStrategyVersion.version).where(
        RetrievalStrategyVersion.id == version_id,
        RetrievalStrategyVersion.user_id == current_user.id,
    )) if version_id is not None else None
    proposal_id = db.scalar(select(RetrievalStrategyVersion.source_proposal_id).where(
        RetrievalStrategyVersion.id == version_id,
        RetrievalStrategyVersion.user_id == current_user.id,
    )) if version_id is not None else None
    return {"version_id": version_id, "version": version, "weights": weights.__dict__,
            "source_proposal_id": proposal_id, "baseline": version_id is None, "mode": mode}


@router.get("/retrieval-strategy/versions", response_model=list[RetrievalStrategyVersionResponse])
def list_retrieval_strategy_versions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    active_id = db.scalar(select(UserRetrievalStrategy.strategy_version_id).where(
        UserRetrievalStrategy.user_id == current_user.id,
    ))
    versions = db.scalars(select(RetrievalStrategyVersion).where(
        RetrievalStrategyVersion.user_id == current_user.id,
    ).order_by(RetrievalStrategyVersion.version.desc())).all()
    return [{"version_id": item.id, "version": item.version, "weights": {key: value for key, value in item.weights.items() if key != "mode"},
             "mode": item.weights.get("mode", "lexical"),
             "source_proposal_id": item.source_proposal_id, "active": item.id == active_id}
            for item in versions]


@router.post("/proposals/{proposal_id}/adopt", response_model=RetrievalStrategyResponse)
def adopt_retrieval_proposal(
    proposal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
        proposal = db.scalar(select(ImprovementProposal).where(
            ImprovementProposal.id == proposal_id,
            ImprovementProposal.user_id == current_user.id,
        ).with_for_update())
        if proposal is None:
            raise HTTPException(status_code=404, detail="Improvement proposal not found")
        if proposal.status != "approved" or proposal.target_type != "retrieval_strategy" or proposal.evaluation_run_id is None:
            raise HTTPException(status_code=409, detail="Only an approved, evaluated retrieval proposal can be adopted")
        run = db.scalar(select(EvaluationRun).where(
            EvaluationRun.id == proposal.evaluation_run_id,
            EvaluationRun.user_id == current_user.id,
        ))
        if run is None or run.status != "completed" or (
            run.baseline_version, run.candidate_version
        ) != (proposal.baseline_version, proposal.candidate_version):
            raise HTTPException(status_code=409, detail="The proposal evaluation is unavailable or does not match its versions")
        metrics = run.metrics if run is not None else {}
        baseline = metrics.get("baseline", {})
        candidate = metrics.get("candidate", {})
        if any(candidate.get(metric, -1) < baseline.get(metric, 0) for metric in (
            "precision_at_k", "recall_at_k", "mean_reciprocal_rank",
        )) or candidate.get("duplicate_rate", 1) > baseline.get("duplicate_rate", 0):
            raise HTTPException(status_code=409, detail="The evaluated candidate does not meet the non-regression gate")
        weights_data = metrics.get("candidate_weights")
        weights = RetrievalWeights(**weights_data).validated()
        version = (db.scalar(select(func.max(RetrievalStrategyVersion.version)).where(
            RetrievalStrategyVersion.user_id == current_user.id,
        )) or 0) + 1
        if version == 1:
            db.add(RetrievalStrategyVersion(
                user_id=current_user.id, version=1,
                weights={"lexical": 0.72, "semantic": 0.0, "confidence": 0.16, "importance": 0.08, "recency": 0.04, "mode": "lexical"},
                source_proposal_id=None,
            ))
            version = 2
        strategy = db.scalar(select(RetrievalStrategyVersion).where(
            RetrievalStrategyVersion.user_id == current_user.id,
            RetrievalStrategyVersion.source_proposal_id == proposal.id,
        ).order_by(RetrievalStrategyVersion.version.desc()))
        if strategy is None:
            strategy = RetrievalStrategyVersion(
                user_id=current_user.id, version=version,
                weights={"lexical": weights.lexical, "semantic": weights.semantic,
                         "confidence": weights.confidence, "importance": weights.importance,
                         "recency": weights.recency, "mode": run.metrics.get("retrieval_mode", "lexical")},
                source_proposal_id=proposal.id,
            )
            db.add(strategy)
            db.flush()
        pointer = db.get(UserRetrievalStrategy, current_user.id)
        if pointer is None:
            db.add(UserRetrievalStrategy(user_id=current_user.id, strategy_version_id=strategy.id))
        else:
            pointer.strategy_version_id = strategy.id
        db.add(ImprovementProposalEvent(
            user_id=current_user.id, proposal_id=proposal.id,
            strategy_version_id=strategy.id, event_type="adopted",
        ))
        db.commit()
        return {"version_id": strategy.id, "version": strategy.version,
                "weights": {key: value for key, value in strategy.weights.items() if key != "mode"},
                "source_proposal_id": proposal.id, "baseline": False,
                "mode": strategy.weights.get("mode", "lexical")}
    except HTTPException:
        db.rollback()
        raise
    except (TypeError, ValueError):
        db.rollback()
        raise HTTPException(status_code=422, detail="The proposal does not contain a valid retrieval strategy") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Retrieval strategy could not be adopted") from None


@router.post("/retrieval-strategy/rollback", response_model=RetrievalStrategyResponse)
def rollback_retrieval_strategy(
    payload: RetrievalStrategyRollback,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
        target = db.scalar(select(RetrievalStrategyVersion).where(
            RetrievalStrategyVersion.id == payload.version_id,
            RetrievalStrategyVersion.user_id == current_user.id,
        ))
        if target is None:
            raise HTTPException(status_code=404, detail="Retrieval strategy version not found")
        pointer = db.get(UserRetrievalStrategy, current_user.id)
        if pointer is None:
            raise HTTPException(status_code=409, detail="There is no adopted retrieval strategy to roll back")
        if pointer.strategy_version_id == target.id:
            raise HTTPException(status_code=409, detail="That retrieval strategy version is already active")
        current = db.scalar(select(RetrievalStrategyVersion).where(
            RetrievalStrategyVersion.id == pointer.strategy_version_id,
            RetrievalStrategyVersion.user_id == current_user.id,
        ))
        if current is None or current.source_proposal_id is None:
            raise HTTPException(status_code=409, detail="The active strategy has no rollback audit record")
        pointer.strategy_version_id = target.id
        db.add(ImprovementProposalEvent(
            user_id=current_user.id, proposal_id=current.source_proposal_id,
            strategy_version_id=target.id, event_type="rolled_back",
        ))
        db.commit()
        return {"version_id": target.id, "version": target.version,
                "weights": {key: value for key, value in target.weights.items() if key != "mode"},
                "source_proposal_id": target.source_proposal_id,
                "baseline": target.source_proposal_id is None,
                "mode": target.weights.get("mode", "lexical")}
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Retrieval strategy could not be rolled back") from None


@router.post("/evaluation/datasets", response_model=EvaluationDatasetResponse, status_code=201)
def create_evaluation_dataset(
    payload: EvaluationDatasetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    cases = [case.model_dump() for case in payload.cases]
    memory_ids = {memory_id for case in cases for memory_id in case["relevant_memory_ids"]}
    owned_ids = set(db.scalars(select(Memory.id).where(
        Memory.user_id == current_user.id,
        Memory.id.in_(memory_ids),
    )).all()) if memory_ids else set()
    if owned_ids != memory_ids:
        raise HTTPException(status_code=422, detail="Evaluation cases must reference only your memories")
    dataset = EvaluationDataset(user_id=current_user.id, name=payload.name.strip(), cases=cases)
    try:
        db.add(dataset)
        db.flush()
        for case_index, case in enumerate(cases):
            for memory_id in case["relevant_memory_ids"]:
                record_learning_signal(
                    db,
                    user_id=current_user.id,
                    signal_type="retrieval_relevance",
                    source_type="evaluation_dataset",
                    source_ref=f"{dataset.id}:{case_index}:{memory_id}",
                    signal_key="retrieval.memory_marked_relevant",
                    outcome="positive",
                    explicit=True,
                )
        db.commit()
        db.refresh(dataset)
        return dataset
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Evaluation dataset could not be saved") from None


@router.get("/evaluation/datasets", response_model=list[EvaluationDatasetResponse])
def list_evaluation_datasets(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.scalars(select(EvaluationDataset).where(
        EvaluationDataset.user_id == current_user.id
    ).order_by(EvaluationDataset.updated_at.desc(), EvaluationDataset.id.desc()).limit(limit)).all()


@router.post("/evaluation/datasets/{dataset_id}/runs", response_model=EvaluationRunResponse, status_code=201)
def run_retrieval_evaluation(
    dataset_id: int,
    payload: EvaluationRunCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    dataset = db.scalar(select(EvaluationDataset).where(
        EvaluationDataset.id == dataset_id,
        EvaluationDataset.user_id == current_user.id,
    ))
    if dataset is None:
        raise HTTPException(status_code=404, detail="Evaluation dataset not found")
    relevant_ids = {memory_id for case in dataset.cases for memory_id in case["relevant_memory_ids"]}
    owned_ids = set(db.scalars(select(Memory.id).where(
        Memory.user_id == current_user.id,
        Memory.id.in_(relevant_ids),
    )).all()) if relevant_ids else set()
    if owned_ids != relevant_ids:
        raise HTTPException(status_code=422, detail="Evaluation cases must reference only your memories")

    cases = [RetrievalCase(
        user_id=current_user.id,
        query=case["query"],
        relevant_memory_ids=frozenset(case["relevant_memory_ids"]),
    ) for case in dataset.cases]
    candidate_weights = RetrievalWeights(**payload.candidate_weights.model_dump()).validated()
    if payload.retrieval_mode in {"semantic", "hybrid"} and candidate_weights.semantic <= 0:
        raise HTTPException(status_code=422, detail="Semantic and hybrid evaluations require a positive semantic weight")
    embedding_provider = metered_embedding_provider(
        db,
        current_user.id,
        configured_embedding_provider(settings.ollama_urls, settings.ollama_embedding_model),
        settings.ollama_embedding_model,
    )
    try:
        active_id, active_weights, active_mode = active_retrieval_strategy(db, user_id=current_user.id)
        baseline_weights = (
            active_weights
            if active_id is not None and active_weights is not None and active_mode == payload.retrieval_mode
            else baseline_weights_for_mode(payload.retrieval_mode)
        )
        baseline_version_number = db.scalar(select(RetrievalStrategyVersion.version).where(
            RetrievalStrategyVersion.id == active_id,
            RetrievalStrategyVersion.user_id == current_user.id,
        )) if active_id is not None and active_mode == payload.retrieval_mode else None
        baseline_metrics = evaluate_retrieval(db, cases, k=payload.k, weights=baseline_weights,
                                              mode=payload.retrieval_mode, embedding_provider=embedding_provider)
        candidate_metrics = evaluate_retrieval(db, cases, k=payload.k, weights=candidate_weights,
                                               mode=payload.retrieval_mode, embedding_provider=embedding_provider)
        evidence_assessment = assess_retrieval_evidence(
            len(cases),
            sum(len(case.relevant_memory_ids) for case in cases),
            baseline_metrics,
            candidate_metrics,
        )
        metrics = {
            "baseline": baseline_metrics,
            "candidate": candidate_metrics,
            "delta": {
                "precision_at_k": round(candidate_metrics["precision_at_k"] - baseline_metrics["precision_at_k"], 4),
                "recall_at_k": round(candidate_metrics["recall_at_k"] - baseline_metrics["recall_at_k"], 4),
                "mean_reciprocal_rank": round(candidate_metrics["mean_reciprocal_rank"] - baseline_metrics["mean_reciprocal_rank"], 4),
            },
            "candidate_weights": payload.candidate_weights.model_dump(),
            "retrieval_mode": payload.retrieval_mode,
            **evidence_assessment,
        }
        run = EvaluationRun(
            user_id=current_user.id,
            dataset_id=dataset.id,
            dataset_version=dataset.version,
            baseline_version=(
                f"{payload.retrieval_mode}-v{baseline_version_number}"
                if baseline_version_number is not None
                else f"{payload.retrieval_mode}-v1"
            ),
            candidate_version=payload.candidate_version,
            metrics=metrics,
        )
        db.add(run)
        db.flush()
        ranking_deltas = metrics["delta"]
        outcome = (
            "positive"
            if all(value >= 0 for value in ranking_deltas.values())
            and candidate_metrics["duplicate_rate"] <= baseline_metrics["duplicate_rate"]
            and any(value > 0 for value in ranking_deltas.values())
            else "negative"
            if any(value < 0 for value in ranking_deltas.values())
            or candidate_metrics["duplicate_rate"] > baseline_metrics["duplicate_rate"]
            else "neutral"
        )
        record_learning_signal(
            db,
            user_id=current_user.id,
            signal_type="retrieval_outcome",
            source_type="evaluation_run",
            source_ref=str(run.id),
            signal_key=f"retrieval.evaluation.{outcome}",
            outcome=outcome,
            weight=min(1.0, max((abs(value) for value in ranking_deltas.values()), default=0.0)),
        )
        db.commit()
        db.refresh(run)
        return run
    except ProviderUnavailable:
        db.rollback()
        raise HTTPException(status_code=503, detail="Configured semantic evaluation is unavailable") from None
    except ValueError:
        db.rollback()
        raise HTTPException(status_code=503, detail="The active retrieval strategy is unavailable") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Evaluation run could not be saved") from None


@router.post("/evaluation/runs/{run_id}/proposal", response_model=ImprovementProposalResponse, status_code=201)
def propose_evaluated_retrieval_improvement(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a governed proposal only from a measured, non-regressing run."""
    run = db.scalar(select(EvaluationRun).where(
        EvaluationRun.id == run_id,
        EvaluationRun.user_id == current_user.id,
        EvaluationRun.status == "completed",
    ))
    if run is None:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    metrics = run.metrics if isinstance(run.metrics, dict) else {}
    baseline = metrics.get("baseline")
    candidate = metrics.get("candidate")
    weights_data = metrics.get("candidate_weights")
    if not isinstance(baseline, dict) or not isinstance(candidate, dict) or not isinstance(weights_data, dict):
        raise HTTPException(status_code=409, detail="Evaluation evidence is incomplete")
    ranking_metrics = ("precision_at_k", "recall_at_k", "mean_reciprocal_rank")
    try:
        non_regressing = all(
            isinstance(candidate.get(metric), (int, float))
            and isinstance(baseline.get(metric), (int, float))
            and candidate[metric] >= baseline[metric]
            for metric in ranking_metrics
        )
        strictly_better = any(candidate[metric] > baseline[metric] for metric in ranking_metrics)
        duplicate_safe = candidate["duplicate_rate"] <= baseline["duplicate_rate"]
        weights = RetrievalWeights(**weights_data).validated()
    except (KeyError, TypeError, ValueError):
        raise HTTPException(status_code=409, detail="Evaluation evidence is invalid") from None
    if not non_regressing or not duplicate_safe or not strictly_better:
        raise HTTPException(status_code=409, detail="Only a measured, non-regressing improvement can become a proposal")

    try:
        # Serialize per-user proposal version allocation across application instances.
        db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
        version = (db.scalar(select(func.max(ImprovementProposal.version)).where(
            ImprovementProposal.user_id == current_user.id,
            ImprovementProposal.target_type == "retrieval_strategy",
        )) or 0) + 1
        mode = metrics.get("retrieval_mode", "lexical")
        deltas = {metric: round(candidate[metric] - baseline[metric], 4) for metric in ranking_metrics}
        proposal = ImprovementProposal(
            user_id=current_user.id,
            evaluation_run_id=run.id,
            target_type="retrieval_strategy",
            version=version,
            baseline_version=run.baseline_version,
            candidate_version=run.candidate_version,
            reason=(
                "The labelled retrieval evaluation measured a non-regressing candidate. "
                f"Ranking metric deltas: {deltas}. Human approval is required before adoption."
            ),
            proposed_change={"weights": weights.__dict__, "retrieval_mode": mode},
            evidence={"evaluation_run_id": run.id, "metrics": metrics},
        )
        db.add(proposal)
        db.flush()
        db.add(ImprovementProposalEvent(
            user_id=current_user.id, proposal_id=proposal.id, event_type="created",
        ))
        db.commit()
        db.refresh(proposal)
        return proposal
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Proposal version changed; retry the request") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Improvement proposal could not be saved") from None


@router.get("/evaluation/runs", response_model=list[EvaluationRunResponse])
def list_evaluation_runs(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.scalars(select(EvaluationRun).where(
        EvaluationRun.user_id == current_user.id
    ).order_by(EvaluationRun.created_at.desc(), EvaluationRun.id.desc()).limit(limit)).all()


@router.post("/proposals", response_model=ImprovementProposalResponse, status_code=201)
def create_improvement_proposal(
    payload: ImprovementProposalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    evaluation_run = None
    if payload.evaluation_run_id is not None:
        evaluation_run = db.scalar(select(EvaluationRun).where(
            EvaluationRun.id == payload.evaluation_run_id,
            EvaluationRun.user_id == current_user.id,
        ))
        if evaluation_run is None:
            raise HTTPException(status_code=404, detail="Evaluation run not found")
        if (evaluation_run.baseline_version, evaluation_run.candidate_version) != (
            payload.baseline_version, payload.candidate_version
        ):
            raise HTTPException(status_code=409, detail="Proposal versions must match the linked evaluation run")
    try:
        # Serialize proposal version allocation for this account across processes.
        db.scalar(select(User.id).where(User.id == current_user.id).with_for_update())
        version = (db.scalar(select(func.max(ImprovementProposal.version)).where(
            ImprovementProposal.user_id == current_user.id,
            ImprovementProposal.target_type == payload.target_type,
        )) or 0) + 1
        proposal = ImprovementProposal(
            user_id=current_user.id,
            evaluation_run_id=payload.evaluation_run_id,
            target_type=payload.target_type,
            version=version,
            baseline_version=payload.baseline_version,
            candidate_version=payload.candidate_version,
            reason=payload.reason.strip(),
            proposed_change=payload.proposed_change,
            evidence=(
                {"evaluation_run_id": evaluation_run.id, "metrics": evaluation_run.metrics}
                if evaluation_run is not None else payload.evidence
            ),
        )
        db.add(proposal)
        db.flush()
        db.add(ImprovementProposalEvent(user_id=current_user.id, proposal_id=proposal.id, event_type="created"))
        db.commit()
        db.refresh(proposal)
        return proposal
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Proposal version changed; retry the request") from None
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Improvement proposal could not be saved") from None


@router.get("/proposals", response_model=list[ImprovementProposalResponse])
def list_improvement_proposals(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.scalars(select(ImprovementProposal).where(
        ImprovementProposal.user_id == current_user.id
    ).order_by(ImprovementProposal.created_at.desc(), ImprovementProposal.id.desc()).limit(limit)).all()


@router.get("/proposals/{proposal_id}/events")
def list_improvement_proposal_events(
    proposal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if db.scalar(select(ImprovementProposal.id).where(
        ImprovementProposal.id == proposal_id,
        ImprovementProposal.user_id == current_user.id,
    )) is None:
        raise HTTPException(status_code=404, detail="Improvement proposal not found")
    events = db.scalars(select(ImprovementProposalEvent).where(
        ImprovementProposalEvent.proposal_id == proposal_id,
        ImprovementProposalEvent.user_id == current_user.id,
    ).order_by(ImprovementProposalEvent.created_at, ImprovementProposalEvent.id)).all()
    return [{"id": event.id, "event_type": event.event_type, "actor_type": event.actor_type,
             "strategy_version_id": event.strategy_version_id, "created_at": event.created_at} for event in events]


@router.patch("/proposals/{proposal_id}", response_model=ImprovementProposalResponse)
def decide_improvement_proposal(
    proposal_id: int,
    payload: ImprovementProposalDecision,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    proposal = db.scalar(select(ImprovementProposal).where(
        ImprovementProposal.id == proposal_id,
        ImprovementProposal.user_id == current_user.id,
    ).with_for_update())
    if proposal is None:
        raise HTTPException(status_code=404, detail="Improvement proposal not found")
    if proposal.status != "proposed":
        raise HTTPException(status_code=409, detail="Only proposed improvements can be decided")
    try:
        proposal.status = payload.status
        db.add(ImprovementProposalEvent(
            user_id=current_user.id,
            proposal_id=proposal.id,
            event_type=payload.status,
        ))
        db.commit()
        db.refresh(proposal)
        return proposal
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Improvement proposal could not be updated") from None


@router.post("/feedback", response_model=LearningSignalResponse, status_code=201)
def record_explicit_learning_feedback(
    payload: LearningFeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    topic = " ".join(payload.topic.strip().lower().split())
    key = f"user.{payload.kind}.{topic}"[:120]
    try:
        record_learning_signal(
            db,
            user_id=current_user.id,
            signal_type=payload.kind,
            source_type="user_feedback",
            source_ref=str(payload.idempotency_key),
            signal_key=key,
            outcome=payload.outcome,
            explicit=True,
            detail=payload.detail.strip() if payload.detail and payload.detail.strip() else None,
        )
        signal = db.scalar(select(LearningSignal).where(
            LearningSignal.user_id == current_user.id,
            LearningSignal.source_type == "user_feedback",
            LearningSignal.source_ref == str(payload.idempotency_key),
            LearningSignal.signal_type == payload.kind,
        ))
        db.commit()
        if signal is None:
            raise HTTPException(status_code=500, detail="Could not record feedback")
        db.refresh(signal)
        return signal
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=503, detail="Feedback could not be saved") from None


@router.get("/signals", response_model=list[LearningSignalResponse])
def list_learning_signals(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.scalars(select(LearningSignal).where(
        LearningSignal.user_id == current_user.id
    ).order_by(LearningSignal.captured_at.desc(), LearningSignal.id.desc()).limit(limit)).all()


@router.get("/insights")
def get_learning_insights(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    grouped = db.execute(select(
        LearningSignal.signal_type,
        LearningSignal.signal_key,
        LearningSignal.outcome,
        func.count(LearningSignal.id),
        func.sum(func.cast(LearningSignal.explicit, Integer)),
        func.avg(LearningSignal.weight),
    ).where(LearningSignal.user_id == current_user.id).group_by(
        LearningSignal.signal_type, LearningSignal.signal_key, LearningSignal.outcome
    ).order_by(func.count(LearningSignal.id).desc(), LearningSignal.signal_key).limit(100)).all()
    items = [{
        "signal_type": row[0], "signal_key": row[1], "outcome": row[2],
        "count": row[3], "explicit_count": row[4] or 0, "average_weight": round(float(row[5] or 0), 3),
        "interpretation": "Observed evidence only; this summary does not change preferences, permissions, or execution behavior.",
    } for row in grouped]
    by_key: dict[tuple[str, str], list[dict]] = {}
    for item in items:
        if item["signal_type"] in {"feedback", "correction"} and item["explicit_count"] > 0:
            by_key.setdefault((item["signal_type"], item["signal_key"]), []).append(item)
    recurring = []
    for (signal_type, signal_key), outcomes in by_key.items():
        total = sum(item["explicit_count"] for item in outcomes)
        dominant = max(outcomes, key=lambda item: item["explicit_count"])
        if total >= 3 and dominant["explicit_count"] / total >= 0.75:
            recurring.append({
                "signal_type": signal_type,
                "signal_key": signal_key,
                "suggested_interpretation": (
                    "Possible preference: repeated positive feedback" if dominant["outcome"] == "positive"
                    else "Possible avoidance: repeated negative feedback" if dominant["outcome"] == "negative"
                    else "Repeated neutral feedback"
                ),
                "evidence_count": total,
                "confidence": round(dominant["explicit_count"] / total, 3),
                "confirmation_required": True,
                "changes_runtime_behavior": False,
                "candidate": {
                    "candidate_type": "possible_preference" if dominant["outcome"] == "positive" else "possible_avoidance",
                    "memory_kind": "preference",
                    "status": "requires_confirmation",
                    "evidence_count": total,
                    "confidence": round(dominant["explicit_count"] / total, 3),
                    "source_signal_key": signal_key,
                },
            })
    return {"items": items, "recurring_patterns": recurring}


@router.delete("/signals/{signal_id}", status_code=204)
def delete_learning_signal(
    signal_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    signal = db.scalar(select(LearningSignal).where(
        LearningSignal.id == signal_id, LearningSignal.user_id == current_user.id
    ))
    if signal is None:
        raise HTTPException(status_code=404, detail="Learning signal not found")
    db.delete(signal)
    db.commit()
    return None


def _ensure_goal(db: Session, goal_id: int | None, user_id: int) -> None:
    if goal_id is None:
        return
    goal = db.scalar(select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id))
    if goal is None:
        raise HTTPException(status_code=404, detail="Goal not found")


def _ensure_entry(db: Session, entry_id: int | None, user_id: int) -> None:
    if entry_id is None:
        return
    entry = db.scalar(
        select(KnowledgeEntry).where(
            KnowledgeEntry.id == entry_id, KnowledgeEntry.user_id == user_id
        )
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Knowledge entry not found")


def _get_owned_path(db: Session, path_id: int, user_id: int) -> LearningPath:
    path = db.scalar(
        select(LearningPath)
        .options(selectinload(LearningPath.lessons))
        .where(LearningPath.id == path_id, LearningPath.user_id == user_id)
    )
    if path is None:
        raise HTTPException(status_code=404, detail="Learning path not found")
    return path


@router.get("/paths", response_model=list[LearningPathResponse])
def list_paths(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    status_filter: LearningStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(LearningPath)
        .options(selectinload(LearningPath.lessons))
        .where(LearningPath.user_id == current_user.id)
    )
    if status_filter is not None:
        stmt = stmt.where(LearningPath.status == status_filter)
    stmt = stmt.order_by(LearningPath.updated_at.desc(), LearningPath.id.desc()).offset(skip).limit(limit)
    try:
        return db.scalars(stmt).all()
    except SQLAlchemyError:
        raise HTTPException(status_code=500, detail="Could not retrieve learning paths")


@router.post("/paths", response_model=LearningPathResponse, status_code=status.HTTP_201_CREATED)
def create_path(
    payload: LearningPathCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _ensure_goal(db, payload.goal_id, current_user.id)
    path = LearningPath(
        user_id=current_user.id,
        title=payload.title.strip(),
        topic=payload.topic.strip() if payload.topic else None,
        description=payload.description,
        status=payload.status,
        goal_id=payload.goal_id,
    )
    try:
        db.add(path)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="created",
            entity_type="learning_path",
            entity_id=path.id,
            summary=f"Created learning path '{path.title}'",
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not create learning path")
    return _get_owned_path(db, path.id, current_user.id)


@router.patch("/paths/{path_id}", response_model=LearningPathResponse)
def patch_path(
    path_id: int,
    payload: LearningPathPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    path = _get_owned_path(db, path_id, current_user.id)
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    for non_null in ("title", "status"):
        if non_null in update_data and update_data[non_null] is None:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Field '{non_null}' cannot be null")
    _ensure_goal(db, update_data.get("goal_id"), current_user.id)
    prev_status = path.status
    for k, v in update_data.items():
        if k == "title" and isinstance(v, str):
            path.title = v.strip()
        else:
            setattr(path, k, v)
    action = "completed" if path.status == "completed" and prev_status != "completed" else "updated"
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action=action,
            entity_type="learning_path",
            entity_id=path.id,
            summary=f"{'Completed' if action == 'completed' else 'Updated'} learning path '{path.title}'",
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update learning path")
    return _get_owned_path(db, path.id, current_user.id)


@router.delete("/paths/{path_id}")
def delete_path(
    path_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    path = _get_owned_path(db, path_id, current_user.id)
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="deleted",
            entity_type="learning_path",
            entity_id=path.id,
            summary=f"Deleted learning path '{path.title}'",
        )
        db.delete(path)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete learning path")
    return {"message": "Learning path deleted successfully", "id": path_id}


@router.post("/paths/{path_id}/lessons", response_model=LearningLessonResponse, status_code=status.HTTP_201_CREATED)
def add_lesson(
    path_id: int,
    payload: LearningLessonCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    path = _get_owned_path(db, path_id, current_user.id)
    _ensure_entry(db, payload.knowledge_entry_id, current_user.id)
    lesson = LearningLesson(
        user_id=current_user.id,
        path_id=path.id,
        title=payload.title.strip(),
        notes=payload.notes,
        position=payload.position,
        study_minutes=payload.study_minutes,
        knowledge_entry_id=payload.knowledge_entry_id,
    )
    try:
        db.add(lesson)
        db.flush()
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="created",
            entity_type="learning_lesson",
            entity_id=lesson.id,
            summary=f"Added lesson '{lesson.title}'",
        )
        db.commit()
        db.refresh(lesson)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not add lesson")
    return lesson


@router.patch("/paths/{path_id}/lessons/{lesson_id}", response_model=LearningLessonResponse)
def patch_lesson(
    path_id: int,
    lesson_id: int,
    payload: LearningLessonPatch,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_owned_path(db, path_id, current_user.id)
    lesson = db.scalar(
        select(LearningLesson).where(
            LearningLesson.id == lesson_id,
            LearningLesson.path_id == path_id,
            LearningLesson.user_id == current_user.id,
        )
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    update_data = payload.model_dump(exclude_unset=True)
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields provided for update")
    _ensure_entry(db, update_data.get("knowledge_entry_id"), current_user.id)
    was_done = lesson.is_completed
    for k, v in update_data.items():
        if k == "title" and isinstance(v, str):
            lesson.title = v.strip()
        elif v is None and k in ("title", "is_completed", "position", "study_minutes"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Field '{k}' cannot be null")
        else:
            setattr(lesson, k, v)
    action = "completed" if lesson.is_completed and not was_done else "updated"
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action=action,
            entity_type="learning_lesson",
            entity_id=lesson.id,
            summary=f"{'Completed' if action == 'completed' else 'Updated'} lesson '{lesson.title}'",
        )
        db.commit()
        db.refresh(lesson)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not update lesson")
    return lesson


@router.delete("/paths/{path_id}/lessons/{lesson_id}")
def delete_lesson(
    path_id: int,
    lesson_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _get_owned_path(db, path_id, current_user.id)
    lesson = db.scalar(
        select(LearningLesson).where(
            LearningLesson.id == lesson_id,
            LearningLesson.path_id == path_id,
            LearningLesson.user_id == current_user.id,
        )
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    try:
        record_activity(
            db,
            user_id=current_user.id,
            module="learning",
            action="deleted",
            entity_type="learning_lesson",
            entity_id=lesson.id,
            summary=f"Deleted lesson '{lesson.title}'",
        )
        db.delete(lesson)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Could not delete lesson")
    return {"message": "Lesson deleted successfully", "id": lesson_id}
