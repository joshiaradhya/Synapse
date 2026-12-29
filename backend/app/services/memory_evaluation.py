"""Deterministic retrieval metrics for curated, non-production evaluation cases.

These metrics describe retrieval ranking only; they do not measure answer quality
or claim that the system has learned a user's preferences.
"""

from dataclasses import dataclass
from statistics import mean
from time import perf_counter

from sqlalchemy.orm import Session

from backend.app.services.ai_providers import EmbeddingProvider
from backend.app.services.memory_retrieval import RetrievalWeights, retrieve_memories


@dataclass(frozen=True)
class RetrievalCase:
    user_id: int
    query: str
    relevant_memory_ids: frozenset[int]


def assess_retrieval_evidence(
    case_count: int,
    label_count: int,
    baseline: dict[str, float | int],
    candidate: dict[str, float | int],
) -> dict[str, dict]:
    """Report transparent heuristic strength and scope; never a probability."""
    if case_count < 10:
        evidence_grade = "limited"
    elif case_count < 30:
        evidence_grade = "moderate"
    else:
        evidence_grade = "broader"
    metrics = ("precision_at_k", "recall_at_k", "mean_reciprocal_rank")
    deltas = {name: round(float(candidate[name]) - float(baseline[name]), 4) for name in metrics}
    non_regressing = all(value >= 0 for value in deltas.values()) and float(candidate["duplicate_rate"]) <= float(baseline["duplicate_rate"])
    return {
        "confidence_assessment": {
            "kind": "heuristic_evidence_grade",
            "grade": evidence_grade,
            "case_count": case_count,
            "label_count": label_count,
            "calibrated_probability": False,
            "limitations": "User-curated retrieval labels are a small, scoped sample; this grade is not statistical confidence.",
        },
        "impact_assessment": {
            "scope": "one account's retrieval ranking",
            "measured_metric_deltas": deltas,
            "duplicate_rate_delta": round(float(candidate["duplicate_rate"]) - float(baseline["duplicate_rate"]), 4),
            "regression_screen": "non_regressing" if non_regressing else "regression_detected",
            "operational_risk": "limited: ranking only; no permissions or external side effects change",
            "reversibility": "high: immutable strategy versions and user-controlled rollback are available",
        },
    }


def evaluate_retrieval(
    db: Session,
    cases: list[RetrievalCase],
    *,
    k: int = 5,
    weights: RetrievalWeights | None = None,
    mode: str = "lexical",
    embedding_provider: EmbeddingProvider | None = None,
) -> dict[str, float | int]:
    """Run explicit labelled cases and report top-k ranking/latency measures."""
    if not cases:
        raise ValueError("At least one retrieval evaluation case is required")
    if not 1 <= k <= 20:
        raise ValueError("k must be between 1 and 20")

    precisions: list[float] = []
    recalls: list[float] = []
    reciprocal_ranks: list[float] = []
    latencies: list[float] = []
    duplicate_rates: list[float] = []
    for case in cases:
        started = perf_counter()
        results, measured_ms = retrieve_memories(
            db, user_id=case.user_id, query=case.query, limit=k, weights=weights,
            mode=mode, embedding_provider=embedding_provider,
        )
        latencies.append(max(measured_ms, (perf_counter() - started) * 1000))
        ids = [item.memory.id for item in results]
        hits = set(ids) & case.relevant_memory_ids
        precisions.append(len(hits) / k)
        recalls.append(len(hits) / len(case.relevant_memory_ids) if case.relevant_memory_ids else 1.0)
        reciprocal_ranks.append(next((1.0 / rank for rank, memory_id in enumerate(ids, start=1)
                                      if memory_id in case.relevant_memory_ids), 0.0))
        duplicate_rates.append((len(ids) - len(set(ids))) / len(ids) if ids else 0.0)
    return {
        "case_count": len(cases),
        "k": k,
        "precision_at_k": round(mean(precisions), 4),
        "recall_at_k": round(mean(recalls), 4),
        "mean_reciprocal_rank": round(mean(reciprocal_ranks), 4),
        "duplicate_rate": round(mean(duplicate_rates), 4),
        "mean_latency_ms": round(mean(latencies), 3),
    }
