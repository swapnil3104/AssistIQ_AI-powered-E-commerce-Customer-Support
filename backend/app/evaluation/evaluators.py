"""Answer-quality evaluators (faithfulness & answer relevancy).

Provides a pluggable interface supporting:
- HeuristicOverlapEvaluator: deterministic, offline, zero external dependencies.
- RagasEvaluator: optional adapter used when the `ragas` package is installed.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Sequence

_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "for",
        "from",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "may",
        "my",
        "of",
        "on",
        "or",
        "our",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "we",
        "what",
        "when",
        "which",
        "will",
        "with",
        "you",
        "your",
    }
)


def tokenize_content(text: str) -> list[str]:
    """Lowercase word tokenization excluding common stopwords."""
    if not text:
        return []
    tokens = re.findall(r"[a-z0-9$]+", text.lower())
    return [tok for tok in tokens if tok not in _STOPWORDS and len(tok) > 1]


def split_sentences(text: str) -> list[str]:
    """Split text into non-empty sentence-like segments."""
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


@dataclass
class QualityScores:
    faithfulness: float
    answer_relevancy: float
    backend: str


class AnswerQualityEvaluator(ABC):
    """Abstract evaluator returning faithfulness and answer relevancy in [0, 1]."""

    backend_name: str = "base"

    @abstractmethod
    def score(
        self,
        question: str,
        answer: str,
        contexts: Sequence[str],
        reference_answer: str = "",
        should_abstain: bool = False,
    ) -> QualityScores:
        raise NotImplementedError


_ABSTENTION_MARKERS = (
    "do not have information",
    "don't have information",
    "couldn't find",
    "could not find",
    "not available in the",
    "no relevant",
    "cannot answer",
    "unable to find",
)


def looks_like_abstention(answer: str) -> bool:
    lowered = (answer or "").lower()
    return any(marker in lowered for marker in _ABSTENTION_MARKERS)


class HeuristicOverlapEvaluator(AnswerQualityEvaluator):
    """Deterministic lexical-grounding evaluator for repeatable offline CI checks.

    - Faithfulness: fraction of content tokens in each answer sentence grounded
      in the retrieved context chunks.
    - Answer relevancy: balanced overlap between answer tokens, question tokens,
      and (when provided) reference answer tokens, with explicit abstention handling.
    """

    backend_name: str = "heuristic_overlap"

    def score(
        self,
        question: str,
        answer: str,
        contexts: Sequence[str],
        reference_answer: str = "",
        should_abstain: bool = False,
    ) -> QualityScores:
        abstained = looks_like_abstention(answer)

        if should_abstain:
            if abstained:
                return QualityScores(
                    faithfulness=1.0,
                    answer_relevancy=1.0,
                    backend=self.backend_name,
                )
            return QualityScores(
                faithfulness=0.0,
                answer_relevancy=0.0,
                backend=self.backend_name,
            )

        if not answer.strip() or abstained:
            return QualityScores(
                faithfulness=0.0 if not contexts else 0.25,
                answer_relevancy=0.0,
                backend=self.backend_name,
            )

        context_tokens = set(tokenize_content(" ".join(contexts)))
        sentences = split_sentences(answer) or [answer]

        # Faithfulness: average token grounding across sentences in the answer
        if not context_tokens:
            faithfulness = 0.0
        else:
            sentence_scores: list[float] = []
            for sent in sentences:
                sent_tokens = tokenize_content(sent)
                if not sent_tokens:
                    continue
                grounded = sum(1 for tok in sent_tokens if tok in context_tokens)
                sentence_scores.append(grounded / len(sent_tokens))
            faithfulness = (
                sum(sentence_scores) / len(sentence_scores) if sentence_scores else 0.0
            )

        # Answer relevancy: combine reference-answer recall/F1 and question coverage
        answer_tokens = set(tokenize_content(answer))
        question_tokens = set(tokenize_content(question))

        q_overlap = (
            len(answer_tokens & question_tokens) / len(question_tokens)
            if question_tokens
            else 1.0
        )

        ref_tokens = set(tokenize_content(reference_answer))
        if ref_tokens:
            ref_recall = len(answer_tokens & ref_tokens) / len(ref_tokens)
            ref_prec = (
                len(answer_tokens & ref_tokens) / len(answer_tokens)
                if answer_tokens
                else 0.0
            )
            ref_f1 = (
                (2 * ref_prec * ref_recall) / (ref_prec + ref_recall)
                if (ref_prec + ref_recall) > 0
                else 0.0
            )
            relevancy = 0.3 * q_overlap + 0.7 * ref_f1
        else:
            relevancy = q_overlap

        return QualityScores(
            faithfulness=round(max(0.0, min(1.0, faithfulness)), 4),
            answer_relevancy=round(max(0.0, min(1.0, relevancy)), 4),
            backend=self.backend_name,
        )


class RagasEvaluator(AnswerQualityEvaluator):
    """Optional RAGAS evaluator adapter.

    Falls back gracefully with an informative error if `ragas` is not installed.
    """

    backend_name: str = "ragas"

    def __init__(self) -> None:
        try:
            import ragas  # type: ignore # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "RAGAS is not installed. Install `ragas` or use backend='heuristic_overlap'."
            ) from exc

    def score(
        self,
        question: str,
        answer: str,
        contexts: Sequence[str],
        reference_answer: str = "",
        should_abstain: bool = False,
    ) -> QualityScores:
        from datasets import Dataset  # type: ignore
        from ragas import evaluate  # type: ignore
        from ragas.metrics import answer_relevancy, faithfulness  # type: ignore

        ds = Dataset.from_dict(
            {
                "question": [question],
                "answer": [answer],
                "contexts": [list(contexts)],
                "ground_truth": [reference_answer],
            }
        )
        result = evaluate(ds, metrics=[faithfulness, answer_relevancy])
        faith_val = float(result["faithfulness"][0])
        rel_val = float(result["answer_relevancy"][0])
        return QualityScores(
            faithfulness=round(max(0.0, min(1.0, faith_val)), 4),
            answer_relevancy=round(max(0.0, min(1.0, rel_val)), 4),
            backend=self.backend_name,
        )


def get_evaluator(backend: str = "auto") -> AnswerQualityEvaluator:
    """Resolve the configured answer-quality evaluator backend."""
    normalized = (backend or "auto").lower()
    if normalized == "ragas":
        return RagasEvaluator()
    if normalized == "auto":
        try:
            return RagasEvaluator()
        except RuntimeError:
            return HeuristicOverlapEvaluator()
    return HeuristicOverlapEvaluator()
