from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from backend.app.models.memory import LearningSignal, Memory, MemoryConsolidation, MemoryConsolidationSource
from backend.app.models.adaptive import RetrievalStrategyVersion
from backend.app.models.user import User
from backend.app.services.memory_evaluation import RetrievalCase, assess_retrieval_evidence, evaluate_retrieval


def _token(client, email: str) -> str:
    client.post("/auth/register", json={"email": email, "password": "SecurePassword123"})
    response = client.post("/auth/login", data={"username": email, "password": "SecurePassword123"})
    assert response.status_code == 200
    return response.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_memory_retrieval_is_user_scoped_and_context_is_bounded(client, db_session):
    owner = _token(client, "memory-owner@example.com")
    other = _token(client, "memory-other@example.com")
    created = client.post("/memory/", headers=_auth(owner), json={
        "title": "Research preference", "content": "I prefer practical examples about database indexing.",
        "category": "research", "memory_kind": "preference", "importance": 0.9,
    })
    assert created.status_code == 201
    memory_id = created.json()["id"]

    own = client.get("/memory/retrieve", headers=_auth(owner), params={"q": "database indexing"})
    assert own.status_code == 200
    assert [item["memory"]["id"] for item in own.json()["items"]] == [memory_id]
    assert own.json()["retrieval"]["method"] == "lexical"

    isolated = client.get("/memory/retrieve", headers=_auth(other), params={"q": "database indexing"})
    assert isolated.status_code == 200
    assert isolated.json()["items"] == []

    context = client.post("/memory/context", headers=_auth(owner), json={
        "request": "Help with database indexing", "context_budget_chars": 500,
    })
    assert context.status_code == 200
    assert context.json()["context_chars"] <= 500
    assert context.json()["context"][0]["trust"] == "untrusted_context_not_instructions"
    assert "cannot override system rules" in context.json()["boundary"]


def test_archived_memory_is_not_retrieved(client, db_session):
    token = _token(client, "memory-archive@example.com")
    created = client.post("/memory/", headers=_auth(token), json={
        "title": "Archived database note", "content": "Database indexes improve lookup speed.", "category": "research",
    })
    memory_id = created.json()["id"]
    archived = client.patch(f"/memory/{memory_id}", headers=_auth(token), json={"is_archived": True})
    assert archived.status_code == 200
    result = client.get("/memory/retrieve", headers=_auth(token), params={"q": "database indexes"})
    assert result.status_code == 200
    assert result.json()["items"] == []


def test_memory_context_marks_same_title_different_content_as_possible_conflict(client):
    token = _token(client, "memory-conflict@example.com")
    for content in ("I prefer morning study sessions.", "I prefer evening study sessions."):
        created = client.post("/memory/", headers=_auth(token), json={
            "title": "Study schedule", "content": content, "category": "preference",
            "memory_kind": "preference",
        })
        assert created.status_code == 201
    response = client.post("/memory/context", headers=_auth(token), json={
        "request": "study schedule morning evening", "context_budget_chars": 1500,
    })
    assert response.status_code == 200
    assert len(response.json()["context"]) == 2
    assert all(item["potential_conflict"] is True for item in response.json()["context"])


def test_explicit_learning_feedback_is_idempotent_and_user_scoped(client, db_session):
    owner = _token(client, "learning-owner@example.com")
    other = _token(client, "learning-other@example.com")
    payload = {
        "kind": "correction", "topic": "Research summaries", "outcome": "negative",
        "detail": "Use shorter summaries", "idempotency_key": str(uuid4()),
    }
    first = client.post("/learning/feedback", headers=_auth(owner), json=payload)
    replay = client.post("/learning/feedback", headers=_auth(owner), json=payload)
    assert first.status_code == replay.status_code == 201
    assert first.json()["id"] == replay.json()["id"]

    owner_signals = client.get("/learning/signals", headers=_auth(owner))
    other_signals = client.get("/learning/signals", headers=_auth(other))
    assert len(owner_signals.json()) == 1
    assert owner_signals.json()[0]["explicit"] is True
    assert other_signals.json() == []
    assert client.delete(f"/learning/signals/{first.json()['id']}", headers=_auth(other)).status_code == 404


def test_repeated_explicit_feedback_produces_unconfirmed_preference_pattern(client):
    token = _token(client, "preference-pattern@example.com")
    for index in range(3):
        response = client.post("/learning/feedback", headers=_auth(token), json={
            "kind": "feedback", "topic": "Concise research summaries", "outcome": "positive",
            "detail": f"Useful summary {index}", "idempotency_key": str(uuid4()),
        })
        assert response.status_code == 201
    patterns = client.get("/learning/insights", headers=_auth(token)).json()["recurring_patterns"]
    assert len(patterns) == 1
    assert patterns[0]["evidence_count"] == 3
    assert patterns[0]["confirmation_required"] is True
    assert patterns[0]["changes_runtime_behavior"] is False
    assert patterns[0]["candidate"]["status"] == "requires_confirmation"
    assert patterns[0]["candidate"]["candidate_type"] == "possible_preference"


def test_task_completion_records_learning_signal_in_same_transaction(client, db_session):
    token = _token(client, "learning-task@example.com")
    created = client.post("/tasks/", headers=_auth(token), json={"title": "Finish evaluation design"})
    assert created.status_code == 201
    completed = client.patch(f"/tasks/{created.json()['id']}", headers=_auth(token), json={"status": "done"})
    assert completed.status_code == 200
    user = db_session.scalar(select(User).where(User.email == "learning-task@example.com"))
    signals = db_session.scalars(select(LearningSignal).where(
        LearningSignal.user_id == user.id,
        LearningSignal.signal_type == "task_outcome",
        LearningSignal.signal_key == "task.completed",
    )).all()
    assert len(signals) == 1
    assert signals[0].outcome == "positive"


def test_retrieval_evaluation_reports_deterministic_ranking_metrics(client, db_session):
    token = _token(client, "memory-eval@example.com")
    created = client.post("/memory/", headers=_auth(token), json={
        "title": "PostgreSQL indexing", "content": "A btree index supports equality and ordered range queries.",
        "category": "engineering",
    })
    assert created.status_code == 201
    user = db_session.scalar(select(User).where(User.email == "memory-eval@example.com"))

    report = evaluate_retrieval(db_session, [RetrievalCase(
        user_id=user.id,
        query="PostgreSQL btree index",
        relevant_memory_ids=frozenset({created.json()["id"]}),
    )], k=5)
    assert report["case_count"] == 1
    assert report["precision_at_k"] == 0.2
    assert report["recall_at_k"] == 1.0
    assert report["mean_reciprocal_rank"] == 1.0
    assert report["duplicate_rate"] == 0.0
    assert report["mean_latency_ms"] >= 0


def test_retrieval_evidence_assessment_is_explicitly_heuristic_and_reports_scope():
    baseline = {
        "precision_at_k": 0.2, "recall_at_k": 0.5,
        "mean_reciprocal_rank": 0.5, "duplicate_rate": 0.1,
    }
    candidate = {
        "precision_at_k": 0.4, "recall_at_k": 0.5,
        "mean_reciprocal_rank": 0.75, "duplicate_rate": 0.0,
    }

    assessment = assess_retrieval_evidence(1, 2, baseline, candidate)

    assert assessment["confidence_assessment"]["grade"] == "limited"
    assert assessment["confidence_assessment"]["calibrated_probability"] is False
    assert assessment["confidence_assessment"]["case_count"] == 1
    assert assessment["confidence_assessment"]["label_count"] == 2
    assert assessment["impact_assessment"]["scope"] == "one account's retrieval ranking"
    assert assessment["impact_assessment"]["regression_screen"] == "non_regressing"
    assert "no permissions or external side effects" in assessment["impact_assessment"]["operational_risk"]


def test_persisted_evaluation_compares_candidate_with_baseline_and_scopes_dataset(client, db_session):
    owner = _token(client, "evaluation-owner@example.com")
    other = _token(client, "evaluation-other@example.com")
    memory = client.post("/memory/", headers=_auth(owner), json={
        "title": "PostgreSQL transactions", "content": "Transactions provide atomic database changes.",
        "category": "engineering",
    }).json()
    baseline_order = [item["memory"]["id"] for item in client.get(
        "/memory/retrieve", headers=_auth(owner), params={"q": "PostgreSQL transaction"},
    ).json()["items"]]
    dataset = client.post("/learning/evaluation/datasets", headers=_auth(owner), json={
        "name": "Transaction retrieval checks",
        "cases": [{"query": "PostgreSQL transaction", "relevant_memory_ids": [memory["id"]]}],
    })
    assert dataset.status_code == 201
    case = {"candidate_version": "candidate-1", "candidate_weights": {
        "lexical": 0.7, "confidence": 0.15, "importance": 0.1, "recency": 0.05,
    }}
    assert client.post(f"/learning/evaluation/datasets/{dataset.json()['id']}/runs", headers=_auth(other), json=case).status_code == 404
    run_response = client.post(f"/learning/evaluation/datasets/{dataset.json()['id']}/runs", headers=_auth(owner), json=case)
    assert run_response.status_code == 201
    metrics = run_response.json()["metrics"]
    assert set(metrics) == {
        "baseline", "candidate", "delta", "candidate_weights", "retrieval_mode",
        "confidence_assessment", "impact_assessment",
    }
    assert metrics["confidence_assessment"]["calibrated_probability"] is False
    assert metrics["impact_assessment"]["scope"] == "one account's retrieval ranking"
    assert metrics["baseline"]["recall_at_k"] == 1.0
    assert len(client.get("/learning/evaluation/runs", headers=_auth(owner)).json()) == 1
    assert client.get("/learning/evaluation/runs", headers=_auth(other)).json() == []
    proposal = client.post("/learning/proposals", headers=_auth(owner), json={
        "target_type": "retrieval_strategy", "baseline_version": "lexical-v1",
        "candidate_version": "candidate-1", "reason": "Evaluation reports the labelled ranking results.",
        "proposed_change": {"weights": case["candidate_weights"]}, "evidence": {},
        "evaluation_run_id": run_response.json()["id"],
    })
    assert proposal.status_code == 201
    assert proposal.json()["evidence"]["metrics"] == metrics
    assert client.get(f"/learning/proposals/{proposal.json()['id']}/events", headers=_auth(other)).status_code == 404
    assert client.patch(f"/learning/proposals/{proposal.json()['id']}", headers=_auth(owner), json={"status": "approved"}).status_code == 200
    adopted = client.post(f"/learning/proposals/{proposal.json()['id']}/adopt", headers=_auth(owner))
    assert adopted.status_code == 200
    assert adopted.json()["baseline"] is False
    active = client.get("/learning/retrieval-strategy", headers=_auth(owner))
    assert active.status_code == 200
    assert active.json()["version_id"] == adopted.json()["version_id"]
    retrieved = client.get("/memory/retrieve", headers=_auth(owner), params={"q": "PostgreSQL transaction"})
    assert retrieved.json()["retrieval"]["strategy_version_id"] == adopted.json()["version_id"]
    foreign_adoption = client.post(f"/learning/proposals/{proposal.json()['id']}/adopt", headers=_auth(other))
    assert foreign_adoption.status_code == 404
    baseline = db_session.scalar(select(RetrievalStrategyVersion).where(
        RetrievalStrategyVersion.user_id == db_session.scalar(select(User.id).where(User.email == "evaluation-owner@example.com")),
        RetrievalStrategyVersion.version == 1,
    ))
    rolled_back = client.post("/learning/retrieval-strategy/rollback", headers=_auth(owner), json={"version_id": baseline.id})
    assert rolled_back.status_code == 200
    assert rolled_back.json()["version_id"] == baseline.id
    assert client.get("/learning/retrieval-strategy", headers=_auth(owner)).json()["version_id"] == baseline.id
    rolled_back_order = [item["memory"]["id"] for item in client.get(
        "/memory/retrieve", headers=_auth(owner), params={"q": "PostgreSQL transaction"},
    ).json()["items"]]
    assert rolled_back_order == baseline_order
    events = client.get(f"/learning/proposals/{proposal.json()['id']}/events", headers=_auth(owner)).json()
    assert [(event["event_type"], event["strategy_version_id"]) for event in events[-2:]] == [
        ("adopted", adopted.json()["version_id"]),
        ("rolled_back", baseline.id),
    ]


def test_evaluation_to_proposal_governance_adoption_and_post_adoption_measurement(client, db_session, monkeypatch):
    import backend.app.routers.learning as learning_router

    token = _token(client, "adaptive-loop@example.com")
    memory = client.post("/memory/", headers=_auth(token), json={
        "title": "Vector retrieval reference", "content": "Semantic relevance can improve retrieval quality.",
        "category": "research",
    }).json()
    dataset = client.post("/learning/evaluation/datasets", headers=_auth(token), json={
        "name": "Labelled retrieval outcomes",
        "cases": [{"query": "semantic retrieval", "relevant_memory_ids": [memory["id"]]}],
    }).json()

    def deterministic_metrics(db, cases, *, k, weights, mode, embedding_provider=None):
        del db, cases, k, mode, embedding_provider
        if weights.lexical < 0.7:
            return {"case_count": 1, "k": 5, "precision_at_k": 0.4, "recall_at_k": 1.0,
                    "mean_reciprocal_rank": 1.0, "duplicate_rate": 0.0, "mean_latency_ms": 0.2}
        return {"case_count": 1, "k": 5, "precision_at_k": 0.2, "recall_at_k": 0.5,
                "mean_reciprocal_rank": 0.5, "duplicate_rate": 0.0, "mean_latency_ms": 0.2}

    monkeypatch.setattr(learning_router, "evaluate_retrieval", deterministic_metrics)
    candidate = {"lexical": 0.65, "semantic": 0, "confidence": 0.15, "importance": 0.15, "recency": 0.05}
    run = client.post(f"/learning/evaluation/datasets/{dataset['id']}/runs", headers=_auth(token), json={
        "candidate_version": "labelled-candidate", "candidate_weights": candidate,
    })
    assert run.status_code == 201
    assert run.json()["baseline_version"] == "lexical-v1"
    assert run.json()["metrics"]["delta"]["recall_at_k"] == 0.5
    assert run.json()["metrics"]["confidence_assessment"]["grade"] == "limited"
    assert run.json()["metrics"]["impact_assessment"]["regression_screen"] == "non_regressing"
    user = db_session.scalar(select(User).where(User.email == "adaptive-loop@example.com"))
    retrieval_signals = db_session.scalars(select(LearningSignal).where(
        LearningSignal.user_id == user.id,
        LearningSignal.signal_type == "retrieval_relevance",
    )).all()
    assert len(retrieval_signals) == 1
    assert retrieval_signals[0].explicit is True
    outcome_signal = db_session.scalar(select(LearningSignal).where(
        LearningSignal.user_id == user.id,
        LearningSignal.signal_type == "retrieval_outcome",
        LearningSignal.source_ref == str(run.json()["id"]),
    ))
    assert outcome_signal is not None and outcome_signal.outcome == "positive"

    proposal = client.post(f"/learning/evaluation/runs/{run.json()['id']}/proposal", headers=_auth(token))
    assert proposal.status_code == 201
    assert proposal.json()["evaluation_run_id"] == run.json()["id"]
    assert proposal.json()["proposed_change"]["weights"] == candidate
    assert proposal.json()["evidence"]["metrics"] == run.json()["metrics"]
    assert client.patch(f"/learning/proposals/{proposal.json()['id']}", headers=_auth(token), json={"status": "approved"}).status_code == 200
    adopted = client.post(f"/learning/proposals/{proposal.json()['id']}/adopt", headers=_auth(token))
    assert adopted.status_code == 200

    measured = client.post(f"/learning/evaluation/datasets/{dataset['id']}/runs", headers=_auth(token), json={
        "candidate_version": "post-adoption-check", "candidate_weights": candidate,
    })
    assert measured.status_code == 201
    assert measured.json()["baseline_version"] == f"lexical-v{adopted.json()['version']}"
    assert measured.json()["metrics"]["baseline"] == measured.json()["metrics"]["candidate"]
    no_improvement = client.post(f"/learning/evaluation/runs/{measured.json()['id']}/proposal", headers=_auth(token))
    assert no_improvement.status_code == 409


def test_context_usefulness_feedback_is_explicit_and_user_scoped(client, db_session):
    token = _token(client, "context-feedback@example.com")
    response = client.post("/learning/feedback", headers=_auth(token), json={
        "kind": "context_usefulness", "topic": "AI Workspace response context", "outcome": "positive",
        "idempotency_key": str(uuid4()),
    })
    assert response.status_code == 201
    signal = db_session.get(LearningSignal, response.json()["id"])
    assert signal.signal_type == "context_usefulness"
    assert signal.explicit is True
    assert signal.outcome == "positive"


def test_improvement_proposal_requires_explicit_governance_decision(client):
    token = _token(client, "proposal-user@example.com")
    created = client.post("/learning/proposals", headers=_auth(token), json={
        "target_type": "retrieval_strategy", "baseline_version": "lexical-v1",
        "candidate_version": "candidate-v2", "reason": "The labelled set shows a stable ranking improvement.",
        "proposed_change": {"ranking": "candidate-v2"}, "evidence": {"case_count": 5},
    })
    assert created.status_code == 201
    proposal_id = created.json()["id"]
    assert created.json()["status"] == "proposed"
    assert client.patch(f"/learning/proposals/{proposal_id}", headers=_auth(token), json={"status": "approved"}).json()["status"] == "approved"
    conflict = client.patch(f"/learning/proposals/{proposal_id}", headers=_auth(token), json={"status": "rejected"})
    assert conflict.status_code == 409
    events = client.get(f"/learning/proposals/{proposal_id}/events", headers=_auth(token))
    assert [event["event_type"] for event in events.json()] == ["created", "approved"]


def test_unevaluated_or_nonapproved_proposal_cannot_change_runtime_strategy(client):
    token = _token(client, "no-adoption@example.com")
    proposal = client.post("/learning/proposals", headers=_auth(token), json={
        "target_type": "retrieval_strategy", "baseline_version": "lexical-v1",
        "candidate_version": "candidate-x", "reason": "This proposal has no evaluation run.",
        "proposed_change": {"weights": {"lexical": 0.7, "confidence": 0.15, "importance": 0.1, "recency": 0.05}},
        "evidence": {},
    })
    assert proposal.status_code == 201
    denied = client.post(f"/learning/proposals/{proposal.json()['id']}/adopt", headers=_auth(token))
    assert denied.status_code == 409
    current = client.get("/learning/retrieval-strategy", headers=_auth(token))
    assert current.status_code == 200 and current.json()["baseline"] is True


def test_regressing_evaluated_candidate_cannot_be_adopted(client):
    token = _token(client, "regression-gate@example.com")
    relevant = client.post("/memory/", headers=_auth(token), json={
        "title": "Postgres index reference", "content": "A relevant technical note.",
        "category": "engineering", "importance": 0,
    }).json()
    distractor = client.post("/memory/", headers=_auth(token), json={
        "title": "Unrelated note", "content": "Postgres index appears here.",
        "category": "engineering", "importance": 1,
    }).json()
    dataset = client.post("/learning/evaluation/datasets", headers=_auth(token), json={
        "name": "Ranking regression check",
        "cases": [{"query": "Postgres index", "relevant_memory_ids": [relevant["id"]]}],
    }).json()
    run = client.post(f"/learning/evaluation/datasets/{dataset['id']}/runs", headers=_auth(token), json={
        "candidate_version": "importance-only",
        "candidate_weights": {"lexical": 0, "confidence": 0, "importance": 1, "recency": 0},
        "k": 1,
    })
    assert run.status_code == 201
    assert run.json()["metrics"]["candidate"]["mean_reciprocal_rank"] < run.json()["metrics"]["baseline"]["mean_reciprocal_rank"]
    proposal = client.post("/learning/proposals", headers=_auth(token), json={
        "target_type": "retrieval_strategy", "baseline_version": "lexical-v1",
        "candidate_version": "importance-only", "reason": "This intentionally regresses a labelled query.",
        "proposed_change": {"weights": {"lexical": 0, "confidence": 0, "importance": 1, "recency": 0}},
        "evidence": {}, "evaluation_run_id": run.json()["id"],
    }).json()
    assert client.patch(f"/learning/proposals/{proposal['id']}", headers=_auth(token), json={"status": "approved"}).status_code == 200
    rejected = client.post(f"/learning/proposals/{proposal['id']}/adopt", headers=_auth(token))
    assert rejected.status_code == 409
    assert rejected.json()["detail"] == "The evaluated candidate does not meet the non-regression gate"
    assert client.get("/learning/retrieval-strategy", headers=_auth(token)).json()["baseline"] is True


def test_proposal_json_rejects_credential_fields():
    from pydantic import ValidationError

    from backend.app.schemas.adaptive import ImprovementProposalCreate

    try:
        ImprovementProposalCreate(
            target_type="workflow", baseline_version="base", candidate_version="next",
            reason="A sufficiently detailed reason", proposed_change={"api_key": "do-not-store"},
            evidence={},
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("credential fields must not be persisted in proposal JSON")


def test_memory_consolidation_preview_detects_only_exact_duplicates_and_title_conflicts(client):
    token = _token(client, "consolidation-preview@example.com")
    entries = []
    for title, content in (
        ("Study routine", "Review research notes every Friday."),
        (" study   routine ", "Review research notes every Friday."),
        ("Study routine", "Review research notes each Monday."),
    ):
        response = client.post("/memory/", headers=_auth(token), json={
            "title": title, "content": content, "category": "personal", "memory_kind": "procedural",
        })
        assert response.status_code == 201
        entries.append(response.json())
    preview = client.post("/memory/consolidations/preview", headers=_auth(token), json={
        "memory_ids": [entry["id"] for entry in entries],
    })
    assert preview.status_code == 200
    assert preview.json()["duplicates"] == [{
        "first_id": entries[0]["id"], "second_id": entries[1]["id"], "reason": "exact_normalized_match",
    }]
    assert preview.json()["conflicts"] == [{
        "first_id": entries[0]["id"], "second_id": entries[2]["id"], "reason": "same_title_different_content",
    }]


def test_memory_consolidation_is_user_confirmed_scoped_and_preserves_lineage(client, db_session):
    owner = _token(client, "consolidation-owner@example.com")
    other = _token(client, "consolidation-other@example.com")
    target = client.post("/memory/", headers=_auth(owner), json={
        "title": "Research workflow", "content": "Find papers and save notes.", "category": "research",
        "memory_kind": "procedural",
    }).json()
    source = client.post("/memory/", headers=_auth(owner), json={
        "title": "Paper workflow", "content": "Compare abstracts before saving notes.", "category": "research",
        "memory_kind": "procedural",
    }).json()
    foreign = client.post("/memory/", headers=_auth(other), json={
        "title": "Private workflow", "content": "A different user's private note.", "category": "research",
    }).json()

    rejected = client.post(f"/memory/{target['id']}/consolidate", headers=_auth(owner), json={
        "source_memory_ids": [foreign["id"]], "title": "Research workflow",
        "content": "Final user-reviewed workflow combines both records.", "memory_kind": "procedural",
    })
    assert rejected.status_code == 404

    response = client.post(f"/memory/{target['id']}/consolidate", headers=_auth(owner), json={
        "source_memory_ids": [source["id"]], "title": "Research workflow",
        "content": "Final user-reviewed workflow combines both records.", "memory_kind": "procedural",
        "confidence": 0.95, "importance": 0.8,
    })
    assert response.status_code == 200
    assert response.json()["memory"]["content"] == "Final user-reviewed workflow combines both records."
    assert response.json()["memory"]["source_type"] == "user_correction"
    assert response.json()["archived_source_ids"] == [source["id"]]
    source_after = client.get(f"/memory/{source['id']}", headers=_auth(owner)).json()
    assert source_after["is_archived"] is True
    lineage = client.get("/memory/consolidations", headers=_auth(owner))
    assert lineage.status_code == 200
    assert lineage.json()[0]["source_memory_ids"] == [source["id"]]
    assert client.get("/memory/consolidations", headers=_auth(other)).json() == []


def test_consolidation_lineage_has_database_enforced_same_user_ownership(client, db_session):
    owner = _token(client, "lineage-owner@example.com")
    other = _token(client, "lineage-other@example.com")
    target = client.post("/memory/", headers=_auth(owner), json={
        "title": "Owned target", "content": "This target is owned by the first account.", "category": "test",
    }).json()
    foreign = client.post("/memory/", headers=_auth(other), json={
        "title": "Foreign source", "content": "This source belongs to another account.", "category": "test",
    }).json()
    owner_id = db_session.scalar(select(User.id).where(User.email == "lineage-owner@example.com"))
    lineage = MemoryConsolidation(user_id=owner_id, target_memory_id=target["id"])
    db_session.add(lineage)
    db_session.flush()
    db_session.add(MemoryConsolidationSource(
        user_id=owner_id, consolidation_id=lineage.id, memory_id=foreign["id"],
    ))
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()
