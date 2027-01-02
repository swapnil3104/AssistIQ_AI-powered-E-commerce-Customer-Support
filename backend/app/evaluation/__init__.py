"""Phase 8 RAG evaluation package."""

from app.evaluation.dataset import (
    CorpusChunk,
    EvaluationCorpus,
    GoldenDataset,
    GoldenQuestion,
    list_datasets,
    load_corpus,
    load_dataset,
    load_thresholds,
)
from app.evaluation.evaluators import (
    AnswerQualityEvaluator,
    HeuristicOverlapEvaluator,
    QualityScores,
    RagasEvaluator,
    get_evaluator,
)
from app.evaluation.metrics import (
    context_precision_at_k,
    context_recall_at_k,
    hit_rate_at_k,
    mrr_at_k,
    summarize_retrieval_metrics,
)
from app.evaluation.runner import (
    EvaluationConfig,
    EvaluationRunResult,
    EvaluationRunner,
    QuestionEvaluationResult,
    compare_runs,
    evaluate_thresholds,
)

__all__ = [
    "AnswerQualityEvaluator",
    "CorpusChunk",
    "EvaluationConfig",
    "EvaluationCorpus",
    "EvaluationRunResult",
    "EvaluationRunner",
    "GoldenDataset",
    "GoldenQuestion",
    "HeuristicOverlapEvaluator",
    "QualityScores",
    "QuestionEvaluationResult",
    "RagasEvaluator",
    "compare_runs",
    "context_precision_at_k",
    "context_recall_at_k",
    "evaluate_thresholds",
    "get_evaluator",
    "hit_rate_at_k",
    "list_datasets",
    "load_corpus",
    "load_dataset",
    "load_thresholds",
    "mrr_at_k",
    "summarize_retrieval_metrics",
]
