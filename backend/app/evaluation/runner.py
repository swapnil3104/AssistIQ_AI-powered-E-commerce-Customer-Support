"""Repeatable RAG evaluation runner comparing baseline and advanced retrieval."""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from collections import Counter
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from pydantic import BaseModel, Field

from app.evaluation.dataset import (
    CorpusChunk,
    EvaluationCorpus,
    GoldenDataset,
    GoldenQuestion,
    load_corpus,
    load_dataset,
)
from app.evaluation.evaluators import (
    AnswerQualityEvaluator,
    get_evaluator,
    looks_like_abstention,
    tokenize_content,
)
from app.evaluation.metrics import (
    context_precision_at_k,
    context_recall_at_k,
    hit_rate_at_k,
    mrr_at_k,
    summarize_retrieval_metrics,
)

RetrievalMode = Literal["baseline", "advanced"]
DEFAULT_ABSTENTION_ANSWER = (
    "I do not have information about that in the available policy documents."
)


class EvaluationConfig(BaseModel):
    dataset_name: str = "golden_v1"
    retrieval_mode: RetrievalMode = "advanced"
    top_k: int = Field(default=3, ge=1, le=20)
    rrf_k: int = Field(default=60, ge=1, le=200)
    enable_reranker: bool = True
    evidence_threshold: float = Field(default=0.18, ge=0.0, le=1.0)
    context_budget_tokens: int = Field(default=3000, ge=100, le=16000)
    model_name: str = "deterministic-extractive-v1"
    prompt_version: str = "grounding-v1"
    index_version: str = "corpus-v1"
    evaluator_backend: str = "heuristic_overlap"

    def config_hash(self) -> str:
        payload = json.dumps(self.model_dump(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


class QuestionEvaluationResult(BaseModel):
    question_id: str
    question: str
    category: str
    should_abstain: bool
    expected_chunk_ids: List[str]
    expected_document_ids: List[str]
    retrieved_chunk_ids: List[str]
    retrieved_document_ids: List[str]
    top_score: float
    generated_answer: str
    reference_answer: str
    hit_rate_at_k: float
    mrr: float
    context_precision: float
    context_recall: float
    faithfulness: float
    answer_relevancy: float
    latency_ms: float
    failed: bool
    failure_reasons: List[str] = Field(default_factory=list)


class EvaluationRunResult(BaseModel):
    dataset_name: str
    dataset_version: str
    dataset_checksum: str
    corpus_checksum: str
    retrieval_mode: RetrievalMode
    config: EvaluationConfig
    config_hash: str
    evaluator_backend: str
    metrics: Dict[str, Any]
    results: List[QuestionEvaluationResult]


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[?!,]{2,}", "?", text.strip())
    return re.sub(r"\s+", " ", cleaned).strip()


def _char_ngrams(text: str, n: int = 3) -> Counter:
    normalized = re.sub(r"\s+", " ", text.lower()).strip()
    if len(normalized) < n:
        return Counter([normalized]) if normalized else Counter()
    return Counter(normalized[i : i + n] for i in range(len(normalized) - n + 1))


def _cosine_counter(a: Counter, b: Counter) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class _DeterministicCorpusRetriever:
    """Self-contained retriever mirroring SupportRAG's baseline & advanced pipelines."""

    def __init__(self, chunks: Sequence[CorpusChunk]) -> None:
        self.chunks = list(chunks)
        self._doc_tokens: List[List[str]] = [
            tokenize_content(f"{c.document_title} {c.section} {c.text}")
            for c in self.chunks
        ]
        self._raw_text_tokens: List[List[str]] = [
            re.findall(r"[a-z0-9$]+", c.text.lower()) for c in self.chunks
        ]
        self._raw_char_ngrams: List[Counter] = [
            _char_ngrams(c.text, n=3) for c in self.chunks
        ]
        self._enriched_char_ngrams: List[Counter] = [
            _char_ngrams(f"{c.document_title} {c.section} {c.text}", n=3)
            for c in self.chunks
        ]

        # Pure-Python BM25 IDF table (deterministic, zero external deps required)
        self._num_docs = len(self.chunks)
        self._doc_lens = [len(toks) for toks in self._doc_tokens]
        self._avg_dl = (
            sum(self._doc_lens) / self._num_docs if self._num_docs > 0 else 1.0
        )
        self._df: Counter = Counter()
        for toks in self._doc_tokens:
            for tok in set(toks):
                self._df[tok] += 1

    def _bm25_scores(self, query_tokens: Sequence[str], k1: float = 1.5, b: float = 0.75) -> List[float]:
        scores = [0.0] * self._num_docs
        if not query_tokens or self._num_docs == 0:
            return scores
        for idx, doc_toks in enumerate(self._doc_tokens):
            if not doc_toks:
                continue
            tf_map = Counter(doc_toks)
            dl = self._doc_lens[idx]
            score = 0.0
            for qtok in query_tokens:
                tf = tf_map.get(qtok, 0)
                if tf == 0:
                    continue
                df = self._df.get(qtok, 0)
                idf = math.log(1.0 + (self._num_docs - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * (dl / max(self._avg_dl, 1e-6)))
                score += idf * ((tf * (k1 + 1.0)) / denom)
            scores[idx] = score
        return scores

    def retrieve(
        self,
        query: str,
        config: EvaluationConfig,
    ) -> Tuple[List[CorpusChunk], float]:
        """Return (ranked_chunks, top_evidence_score) for the configured mode."""
        if not self.chunks:
            return [], 0.0

        if config.retrieval_mode == "baseline":
            return self._retrieve_baseline(query, config)
        return self._retrieve_advanced(query, config)

    def _retrieve_baseline(
        self,
        query: str,
        config: EvaluationConfig,
    ) -> Tuple[List[CorpusChunk], float]:
        """Simple single-stage dense-like similarity over raw chunk text only."""
        q_raw_tokens = set(re.findall(r"[a-z0-9$]+", query.lower()))
        q_ngrams = _char_ngrams(query, n=3)

        scored: List[Tuple[int, float]] = []
        for idx, doc_raw_toks in enumerate(self._raw_text_tokens):
            ngram_sim = _cosine_counter(q_ngrams, self._raw_char_ngrams[idx])
            overlap = (
                len(q_raw_tokens & set(doc_raw_toks)) / len(q_raw_tokens)
                if q_raw_tokens
                else 0.0
            )
            score = 0.75 * ngram_sim + 0.25 * overlap
            scored.append((idx, score))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        top_score = scored[0][1] if scored else 0.0
        # Baseline uses a slightly higher fixed threshold on similarity score
        if top_score < config.evidence_threshold:
            return [], round(top_score, 4)

        selected = [
            self.chunks[idx]
            for idx, score in scored[: config.top_k]
            if score >= config.evidence_threshold * 0.65
        ]
        return selected, round(top_score, 4)

    def _retrieve_advanced(
        self,
        query: str,
        config: EvaluationConfig,
    ) -> Tuple[List[CorpusChunk], float]:
        """Hybrid dense-like + BM25 → RRF fusion → optional rerank → dedupe/budget."""
        normalized_query = _normalize_text(query)
        q_tokens = tokenize_content(normalized_query)
        q_ngrams = _char_ngrams(normalized_query, n=3)

        # 1. Dense-like similarity scores (enriched with title + section)
        dense_scores = [
            _cosine_counter(q_ngrams, self._enriched_char_ngrams[idx])
            for idx in range(self._num_docs)
        ]
        # 2. BM25 keyword scores
        bm25_scores = self._bm25_scores(q_tokens)

        dense_ranked = sorted(
            range(self._num_docs), key=lambda i: dense_scores[i], reverse=True
        )
        bm25_ranked = sorted(
            range(self._num_docs), key=lambda i: bm25_scores[i], reverse=True
        )

        # 3. RRF fusion
        dense_rank_map = {idx: r + 1 for r, idx in enumerate(dense_ranked)}
        bm25_rank_map = {
            idx: r + 1 for r, idx in enumerate(bm25_ranked) if bm25_scores[idx] > 0.0
        }

        rrf_k = config.rrf_k
        fused_scores: Dict[int, float] = {}
        for idx in range(self._num_docs):
            d_rank = dense_rank_map.get(idx, 10_000)
            b_rank = bm25_rank_map.get(idx, 10_000)
            fused_scores[idx] = (1.0 / (rrf_k + d_rank)) + (1.0 / (rrf_k + b_rank))

        candidates = sorted(
            range(self._num_docs), key=lambda i: fused_scores[i], reverse=True
        )[: max(config.top_k * 2, 6)]

        # 4. Optional reranking boost using token coverage & section/title match
        q_token_set = set(q_tokens)
        reranked: List[Tuple[int, float, float]] = []
        for idx in candidates:
            chunk = self.chunks[idx]
            doc_token_set = set(self._doc_tokens[idx])
            title_section_tokens = set(
                tokenize_content(f"{chunk.document_title} {chunk.section}")
            )
            token_coverage = (
                len(q_token_set & doc_token_set) / len(q_token_set)
                if q_token_set
                else 0.0
            )
            header_coverage = (
                len(q_token_set & title_section_tokens) / len(q_token_set)
                if q_token_set
                else 0.0
            )
            evidence_score = 0.55 * dense_scores[idx] + 0.45 * token_coverage
            if config.enable_reranker:
                rank_score = (
                    0.50 * (fused_scores[idx] * rrf_k)
                    + 0.35 * token_coverage
                    + 0.15 * header_coverage
                )
            else:
                rank_score = fused_scores[idx] * rrf_k
            reranked.append((idx, rank_score, evidence_score))

        reranked.sort(key=lambda item: item[1], reverse=True)
        top_evidence = reranked[0][2] if reranked else 0.0

        # Evidence gate for unanswerable/out-of-scope queries
        if top_evidence < config.evidence_threshold:
            return [], round(top_evidence, 4)

        # 5. Deduplicate overlapping chunks and enforce token budget
        selected: List[CorpusChunk] = []
        seen_word_sets: List[set[str]] = []
        total_tokens = 0
        for idx, _rank_score, evidence_score in reranked:
            if len(selected) >= config.top_k:
                break
            if evidence_score < config.evidence_threshold * 0.65 and selected:
                continue
            chunk = self.chunks[idx]
            words = set(chunk.text.lower().split())
            if any(
                len(words & prev) / max(min(len(words), len(prev)), 1) > 0.7
                for prev in seen_word_sets
                if prev and words
            ):
                continue
            est_tokens = max(1, len(chunk.text) // 4)
            if total_tokens + est_tokens > config.context_budget_tokens:
                break
            selected.append(chunk)
            seen_word_sets.append(words)
            total_tokens += est_tokens

        return selected, round(top_evidence, 4)


def _synthesize_grounded_answer(
    question: str,
    retrieved_chunks: Sequence[CorpusChunk],
) -> str:
    """Create a deterministic grounded answer from the top retrieved evidence."""
    if not retrieved_chunks:
        return DEFAULT_ABSTENTION_ANSWER
    top_chunk = retrieved_chunks[0]
    q_tokens = set(tokenize_content(question))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", top_chunk.text) if s.strip()]
    if not sentences:
        return top_chunk.text

    # Select sentences with highest lexical overlap with the question while preserving order
    scored = [
        (i, len(q_tokens & set(tokenize_content(s))), s)
        for i, s in enumerate(sentences)
    ]
    matched = [item for item in scored if item[1] > 0]
    if matched:
        top_sentences = sorted(matched, key=lambda x: x[1], reverse=True)[:2]
        top_sentences.sort(key=lambda x: x[0])
        return " ".join(item[2] for item in top_sentences)
    return top_chunk.text


def _classify_failures(
    question: GoldenQuestion,
    answer: str,
    hit_rate: float,
    precision: float,
    recall: float,
    faithfulness: float,
    relevancy: float,
) -> List[str]:
    reasons: List[str] = []
    abstained = looks_like_abstention(answer)

    if question.should_abstain:
        if not abstained:
            reasons.append("missed_abstention")
        return reasons

    if abstained:
        reasons.append("false_abstention")
    if hit_rate < 1.0:
        reasons.append("missed_retrieval")
    elif recall < 1.0:
        reasons.append("incomplete_recall")
    if precision < 0.5:
        reasons.append("low_precision")
    if faithfulness < 0.6:
        reasons.append("low_faithfulness")
    if relevancy < 0.45:
        reasons.append("low_relevancy")
    return reasons


class EvaluationRunner:
    """Executes deterministic, reproducible RAG evaluations against golden datasets."""

    def __init__(
        self,
        dataset: Optional[GoldenDataset] = None,
        corpus: Optional[EvaluationCorpus] = None,
        evaluator: Optional[AnswerQualityEvaluator] = None,
    ) -> None:
        self._dataset = dataset
        self._corpus = corpus
        self._evaluator = evaluator

    def run(self, config: EvaluationConfig) -> EvaluationRunResult:
        dataset = self._dataset or load_dataset(config.dataset_name)
        corpus = self._corpus or load_corpus(dataset.corpus_name)
        evaluator = self._evaluator or get_evaluator(config.evaluator_backend)
        retriever = _DeterministicCorpusRetriever(corpus.chunks)

        per_question: List[QuestionEvaluationResult] = []
        raw_summary_rows: List[dict] = []

        for q in dataset.questions:
            start = time.perf_counter()
            retrieved_chunks, top_score = retriever.retrieve(q.question, config)
            answer = _synthesize_grounded_answer(q.question, retrieved_chunks)
            elapsed_ms = (time.perf_counter() - start) * 1000.0

            retrieved_chunk_ids = [c.chunk_id for c in retrieved_chunks]
            retrieved_doc_ids = [c.document_id for c in retrieved_chunks]
            contexts = [c.text for c in retrieved_chunks]

            hr = hit_rate_at_k(retrieved_chunk_ids, q.expected_chunk_ids, config.top_k)
            mrr = mrr_at_k(retrieved_chunk_ids, q.expected_chunk_ids, config.top_k)
            prec = context_precision_at_k(
                retrieved_chunk_ids, q.expected_chunk_ids, config.top_k
            )
            rec = context_recall_at_k(
                retrieved_chunk_ids, q.expected_chunk_ids, config.top_k
            )

            quality = evaluator.score(
                question=q.question,
                answer=answer,
                contexts=contexts,
                reference_answer=q.reference_answer,
                should_abstain=q.should_abstain,
            )

            failure_reasons = _classify_failures(
                question=q,
                answer=answer,
                hit_rate=hr,
                precision=prec,
                recall=rec,
                faithfulness=quality.faithfulness,
                relevancy=quality.answer_relevancy,
            )

            row = QuestionEvaluationResult(
                question_id=q.id,
                question=q.question,
                category=q.category,
                should_abstain=q.should_abstain,
                expected_chunk_ids=q.expected_chunk_ids,
                expected_document_ids=q.expected_document_ids,
                retrieved_chunk_ids=retrieved_chunk_ids,
                retrieved_document_ids=retrieved_doc_ids,
                top_score=top_score,
                generated_answer=answer,
                reference_answer=q.reference_answer,
                hit_rate_at_k=round(hr, 4),
                mrr=round(mrr, 4),
                context_precision=round(prec, 4),
                context_recall=round(rec, 4),
                faithfulness=quality.faithfulness,
                answer_relevancy=quality.answer_relevancy,
                latency_ms=round(elapsed_ms, 2),
                failed=bool(failure_reasons),
                failure_reasons=failure_reasons,
            )
            per_question.append(row)
            raw_summary_rows.append(row.model_dump())

        metrics = summarize_retrieval_metrics(raw_summary_rows)

        return EvaluationRunResult(
            dataset_name=dataset.name,
            dataset_version=dataset.version,
            dataset_checksum=dataset.checksum,
            corpus_checksum=corpus.checksum,
            retrieval_mode=config.retrieval_mode,
            config=config,
            config_hash=config.config_hash(),
            evaluator_backend=evaluator.backend_name,
            metrics=metrics,
            results=per_question,
        )


def compare_runs(
    baseline: EvaluationRunResult | Dict[str, Any],
    advanced: EvaluationRunResult | Dict[str, Any],
) -> Dict[str, Any]:
    """Compare baseline and advanced evaluation runs on the same dataset."""
    b_metrics = (
        baseline.metrics if isinstance(baseline, EvaluationRunResult) else baseline["metrics"]
    )
    a_metrics = (
        advanced.metrics if isinstance(advanced, EvaluationRunResult) else advanced["metrics"]
    )
    b_results = (
        [r.model_dump() for r in baseline.results]
        if isinstance(baseline, EvaluationRunResult)
        else baseline.get("results", [])
    )
    a_results = (
        [r.model_dump() for r in advanced.results]
        if isinstance(advanced, EvaluationRunResult)
        else advanced.get("results", [])
    )

    metric_keys = [
        "hit_rate_at_k",
        "mrr",
        "context_precision",
        "context_recall",
        "faithfulness",
        "answer_relevancy",
        "avg_latency_ms",
        "failure_count",
    ]
    deltas: Dict[str, float] = {}
    for key in metric_keys:
        b_val = float(b_metrics.get(key, 0.0))
        a_val = float(a_metrics.get(key, 0.0))
        deltas[key] = round(a_val - b_val, 4)

    b_map = {r["question_id"]: r for r in b_results}
    a_map = {r["question_id"]: r for r in a_results}
    improved_ids: List[str] = []
    regressed_ids: List[str] = []
    unchanged_ids: List[str] = []

    for qid in sorted(set(b_map.keys()) | set(a_map.keys())):
        b_row = b_map.get(qid)
        a_row = a_map.get(qid)
        if not b_row or not a_row:
            continue
        b_score = float(b_row.get("mrr", 0.0)) + float(b_row.get("answer_relevancy", 0.0))
        a_score = float(a_row.get("mrr", 0.0)) + float(a_row.get("answer_relevancy", 0.0))
        if a_score > b_score + 1e-6 or (b_row.get("failed") and not a_row.get("failed")):
            improved_ids.append(qid)
        elif a_score < b_score - 1e-6 or (not b_row.get("failed") and a_row.get("failed")):
            regressed_ids.append(qid)
        else:
            unchanged_ids.append(qid)

    return {
        "baseline_metrics": b_metrics,
        "advanced_metrics": a_metrics,
        "deltas": deltas,
        "improved_question_ids": improved_ids,
        "regressed_question_ids": regressed_ids,
        "unchanged_count": len(unchanged_ids),
    }


def evaluate_thresholds(
    metrics: Dict[str, Any],
    thresholds: Dict[str, float],
) -> Dict[str, Any]:
    """Check evaluation metrics against deterministic CI regression thresholds."""
    checks: List[Dict[str, Any]] = []
    mapping = {
        "min_hit_rate_at_k": ("hit_rate_at_k", ">="),
        "min_mrr": ("mrr", ">="),
        "min_context_precision": ("context_precision", ">="),
        "min_context_recall": ("context_recall", ">="),
        "min_faithfulness": ("faithfulness", ">="),
        "min_answer_relevancy": ("answer_relevancy", ">="),
        "max_avg_latency_ms": ("avg_latency_ms", "<="),
        "max_failure_count": ("failure_count", "<="),
    }

    for thresh_key, target_value in thresholds.items():
        if thresh_key not in mapping:
            continue
        metric_key, op = mapping[thresh_key]
        actual = float(metrics.get(metric_key, 0.0))
        passed = actual >= target_value if op == ">=" else actual <= target_value
        checks.append(
            {
                "threshold": thresh_key,
                "metric": metric_key,
                "operator": op,
                "target": target_value,
                "actual": actual,
                "passed": passed,
            }
        )

    all_passed = all(c["passed"] for c in checks)
    return {"passed": all_passed, "checks": checks}
