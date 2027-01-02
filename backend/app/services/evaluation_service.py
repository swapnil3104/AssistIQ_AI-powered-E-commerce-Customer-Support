"""Service layer for executing, persisting, listing, and comparing RAG evaluations."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.evaluation.dataset import list_datasets
from app.evaluation.runner import (
    EvaluationConfig,
    EvaluationRunResult,
    EvaluationRunner,
    compare_runs,
)
from app.models.EvaluationRun import EvaluationRun


class EvaluationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.runner = EvaluationRunner()

    def available_datasets(self) -> List[dict]:
        return list_datasets()

    def run_and_persist(
        self,
        config: EvaluationConfig,
        created_by: Optional[int] = None,
        name: Optional[str] = None,
        comparison_of_id: Optional[int] = None,
    ) -> dict:
        result: EvaluationRunResult = self.runner.run(config)
        run_name = (
            name
            or f"{config.retrieval_mode}-{result.dataset_name}-v{result.dataset_version}"
        )
        record = EvaluationRun(
            name=run_name,
            dataset_name=result.dataset_name,
            dataset_version=result.dataset_version,
            dataset_checksum=result.dataset_checksum,
            corpus_checksum=result.corpus_checksum,
            retrieval_mode=result.retrieval_mode,
            config_json=result.config.model_dump(),
            config_hash=result.config_hash,
            model_name=result.config.model_name,
            prompt_version=result.config.prompt_version,
            index_version=result.config.index_version,
            evaluator_backend=result.evaluator_backend,
            metrics_json=result.metrics,
            results_json=[r.model_dump() for r in result.results],
            comparison_of_id=comparison_of_id,
            created_by=created_by,
            status="completed",
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record.to_detail_dict()

    def run_comparison(
        self,
        dataset_name: str = "golden_v1",
        top_k: int = 3,
        rrf_k: int = 60,
        enable_reranker: bool = True,
        evidence_threshold: float = 0.18,
        context_budget_tokens: int = 3000,
        model_name: str = "deterministic-extractive-v1",
        prompt_version: str = "grounding-v1",
        index_version: str = "corpus-v1",
        evaluator_backend: str = "heuristic_overlap",
        created_by: Optional[int] = None,
    ) -> Dict[str, Any]:
        baseline_cfg = EvaluationConfig(
            dataset_name=dataset_name,
            retrieval_mode="baseline",
            top_k=top_k,
            rrf_k=rrf_k,
            enable_reranker=False,
            evidence_threshold=evidence_threshold,
            context_budget_tokens=context_budget_tokens,
            model_name=model_name,
            prompt_version=prompt_version,
            index_version=index_version,
            evaluator_backend=evaluator_backend,
        )
        advanced_cfg = EvaluationConfig(
            dataset_name=dataset_name,
            retrieval_mode="advanced",
            top_k=top_k,
            rrf_k=rrf_k,
            enable_reranker=enable_reranker,
            evidence_threshold=evidence_threshold,
            context_budget_tokens=context_budget_tokens,
            model_name=model_name,
            prompt_version=prompt_version,
            index_version=index_version,
            evaluator_backend=evaluator_backend,
        )

        baseline_run = self.run_and_persist(
            baseline_cfg,
            created_by=created_by,
            name=f"compare-baseline-{dataset_name}",
        )
        advanced_run = self.run_and_persist(
            advanced_cfg,
            created_by=created_by,
            name=f"compare-advanced-{dataset_name}",
            comparison_of_id=baseline_run["id"],
        )

        diff = compare_runs(baseline_run, advanced_run)
        return {
            "baseline_run": baseline_run,
            "advanced_run": advanced_run,
            "comparison": diff,
        }

    def list_runs(
        self,
        dataset_name: Optional[str] = None,
        retrieval_mode: Optional[str] = None,
        limit: int = 50,
    ) -> List[dict]:
        query = self.db.query(EvaluationRun)
        if dataset_name:
            query = query.filter(EvaluationRun.dataset_name == dataset_name)
        if retrieval_mode:
            query = query.filter(EvaluationRun.retrieval_mode == retrieval_mode)
        rows = (
            query.order_by(EvaluationRun.created_at.desc(), EvaluationRun.id.desc())
            .limit(limit)
            .all()
        )
        return [row.to_summary_dict() for row in rows]

    def get_run(self, run_id: int) -> Optional[dict]:
        record = self.db.query(EvaluationRun).filter(EvaluationRun.id == run_id).first()
        if not record:
            return None
        return record.to_detail_dict()

    def compare_existing(
        self,
        baseline_id: int,
        advanced_id: int,
    ) -> Optional[Dict[str, Any]]:
        baseline = (
            self.db.query(EvaluationRun).filter(EvaluationRun.id == baseline_id).first()
        )
        advanced = (
            self.db.query(EvaluationRun).filter(EvaluationRun.id == advanced_id).first()
        )
        if not baseline or not advanced:
            return None
        b_dict = baseline.to_detail_dict()
        a_dict = advanced.to_detail_dict()
        return {
            "baseline_run": b_dict,
            "advanced_run": a_dict,
            "comparison": compare_runs(b_dict, a_dict),
        }
