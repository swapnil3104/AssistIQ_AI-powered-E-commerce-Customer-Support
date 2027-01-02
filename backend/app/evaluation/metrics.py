"""Deterministic retrieval and latency metrics for RAG evaluation."""

from __future__ import annotations

import math
from typing import Iterable, List, Sequence


def hit_rate_at_k(
    retrieved_ids: Sequence[str],
    expected_ids: Sequence[str],
    k: int,
) -> float:
    """Return 1.0 if at least one expected ID appears in the top-k results, else 0.0.

    When expected_ids is empty (abstention question), returns 1.0 if no IDs were retrieved.
    """
    if k <= 0:
        return 0.0
    top_k = list(retrieved_ids[:k])
    expected = set(expected_ids)
    if not expected:
        return 1.0 if not top_k else 0.0
    return 1.0 if any(item in expected for item in top_k) else 0.0


def mrr_at_k(
    retrieved_ids: Sequence[str],
    expected_ids: Sequence[str],
    k: int,
) -> float:
    """Return Reciprocal Rank (1/rank) of the first relevant item in top-k."""
    if k <= 0:
        return 0.0
    expected = set(expected_ids)
    if not expected:
        return 1.0 if not retrieved_ids[:k] else 0.0
    for idx, item in enumerate(retrieved_ids[:k], start=1):
        if item in expected:
            return 1.0 / idx
    return 0.0


def context_precision_at_k(
    retrieved_ids: Sequence[str],
    expected_ids: Sequence[str],
    k: int,
) -> float:
    """Compute position-weighted precision (Average Precision@K).

    Rewards placing relevant chunks earlier in the ranked retrieval output.
    """
    if k <= 0:
        return 0.0
    expected = set(expected_ids)
    top_k = list(retrieved_ids[:k])
    if not expected:
        return 1.0 if not top_k else 0.0
    if not top_k:
        return 0.0

    hits = 0
    precision_sum = 0.0
    seen: set[str] = set()
    for rank, item in enumerate(top_k, start=1):
        if item in expected and item not in seen:
            hits += 1
            seen.add(item)
            precision_sum += hits / rank

    denom = min(len(expected), k)
    return precision_sum / denom if denom > 0 else 0.0


def context_recall_at_k(
    retrieved_ids: Sequence[str],
    expected_ids: Sequence[str],
    k: int,
) -> float:
    """Return the fraction of expected IDs recovered within the top-k results."""
    if k <= 0:
        return 0.0
    expected = set(expected_ids)
    top_k = set(retrieved_ids[:k])
    if not expected:
        return 1.0 if not top_k else 0.0
    return len(expected & top_k) / len(expected)


def mean_score(values: Iterable[float]) -> float:
    """Compute arithmetic mean, returning 0.0 for an empty iterable."""
    items = list(values)
    if not items:
        return 0.0
    return sum(items) / len(items)


def percentile(values: Sequence[float], p: float) -> float:
    """Compute linear-interpolated percentile (0 <= p <= 100)."""
    if not values:
        return 0.0
    sorted_vals = sorted(values)
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    rank = (max(0.0, min(100.0, p)) / 100.0) * (len(sorted_vals) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return float(sorted_vals[low])
    weight = rank - low
    return float(sorted_vals[low] * (1.0 - weight) + sorted_vals[high] * weight)


def summarize_retrieval_metrics(
    per_question: List[dict],
) -> dict:
    """Aggregate per-question retrieval, answer quality, and latency metrics."""
    latencies = [float(item["latency_ms"]) for item in per_question]
    return {
        "sample_count": len(per_question),
        "hit_rate_at_k": round(mean_score(item["hit_rate_at_k"] for item in per_question), 4),
        "mrr": round(mean_score(item["mrr"] for item in per_question), 4),
        "context_precision": round(
            mean_score(item["context_precision"] for item in per_question), 4
        ),
        "context_recall": round(
            mean_score(item["context_recall"] for item in per_question), 4
        ),
        "faithfulness": round(mean_score(item["faithfulness"] for item in per_question), 4),
        "answer_relevancy": round(
            mean_score(item["answer_relevancy"] for item in per_question), 4
        ),
        "avg_latency_ms": round(mean_score(latencies), 2),
        "p50_latency_ms": round(percentile(latencies, 50), 2),
        "p95_latency_ms": round(percentile(latencies, 95), 2),
        "failure_count": sum(1 for item in per_question if item["failed"]),
    }
