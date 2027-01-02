"""Admin-only RAG evaluation API routes (Phase 8)."""

from __future__ import annotations

from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import require_role
from app.evaluation.runner import EvaluationConfig
from app.models import User
from app.services.evaluation_service import EvaluationService

router = APIRouter(prefix="/admin/evaluation", tags=["evaluation"])
_require_admin = Depends(require_role(["admin"]))


class EvaluationRunCreateRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=160)
    dataset_name: str = Field(default="golden_v1", min_length=1, max_length=100)
    retrieval_mode: Literal["baseline", "advanced"] = "advanced"
    top_k: int = Field(default=3, ge=1, le=20)
    rrf_k: int = Field(default=60, ge=1, le=200)
    enable_reranker: bool = True
    evidence_threshold: float = Field(default=0.18, ge=0.0, le=1.0)
    context_budget_tokens: int = Field(default=3000, ge=100, le=16000)
    model_name: str = Field(default="deterministic-extractive-v1", max_length=120)
    prompt_version: str = Field(default="grounding-v1", max_length=80)
    index_version: str = Field(default="corpus-v1", max_length=80)
    evaluator_backend: Literal["auto", "heuristic_overlap", "ragas"] = (
        "heuristic_overlap"
    )


class EvaluationCompareRequest(BaseModel):
    dataset_name: str = Field(default="golden_v1", min_length=1, max_length=100)
    top_k: int = Field(default=3, ge=1, le=20)
    rrf_k: int = Field(default=60, ge=1, le=200)
    enable_reranker: bool = True
    evidence_threshold: float = Field(default=0.18, ge=0.0, le=1.0)
    context_budget_tokens: int = Field(default=3000, ge=100, le=16000)
    model_name: str = Field(default="deterministic-extractive-v1", max_length=120)
    prompt_version: str = Field(default="grounding-v1", max_length=80)
    index_version: str = Field(default="corpus-v1", max_length=80)
    evaluator_backend: Literal["auto", "heuristic_overlap", "ragas"] = (
        "heuristic_overlap"
    )


@router.get("/datasets")
def get_datasets(
    current_user: User = _require_admin,
    db: Session = Depends(get_db),
) -> dict:
    """List available versioned golden evaluation datasets (admin only)."""
    service = EvaluationService(db)
    return {"datasets": service.available_datasets()}


@router.post("/runs", status_code=status.HTTP_201_CREATED)
def create_evaluation_run(
    payload: EvaluationRunCreateRequest,
    current_user: User = _require_admin,
    db: Session = Depends(get_db),
) -> dict:
    """Execute and persist a RAG evaluation run (admin only)."""
    config = EvaluationConfig(
        dataset_name=payload.dataset_name,
        retrieval_mode=payload.retrieval_mode,
        top_k=payload.top_k,
        rrf_k=payload.rrf_k,
        enable_reranker=payload.enable_reranker,
        evidence_threshold=payload.evidence_threshold,
        context_budget_tokens=payload.context_budget_tokens,
        model_name=payload.model_name,
        prompt_version=payload.prompt_version,
        index_version=payload.index_version,
        evaluator_backend=payload.evaluator_backend,
    )
    service = EvaluationService(db)
    try:
        return service.run_and_persist(
            config=config,
            created_by=current_user.id,
            name=payload.name,
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/compare", status_code=status.HTTP_201_CREATED)
def compare_baseline_and_advanced(
    payload: EvaluationCompareRequest,
    current_user: User = _require_admin,
    db: Session = Depends(get_db),
) -> dict:
    """Run baseline and advanced retrieval on the same dataset and compare results."""
    service = EvaluationService(db)
    try:
        return service.run_comparison(
            dataset_name=payload.dataset_name,
            top_k=payload.top_k,
            rrf_k=payload.rrf_k,
            enable_reranker=payload.enable_reranker,
            evidence_threshold=payload.evidence_threshold,
            context_budget_tokens=payload.context_budget_tokens,
            model_name=payload.model_name,
            prompt_version=payload.prompt_version,
            index_version=payload.index_version,
            evaluator_backend=payload.evaluator_backend,
            created_by=current_user.id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/runs")
def list_evaluation_runs(
    dataset_name: Optional[str] = Query(default=None),
    retrieval_mode: Optional[Literal["baseline", "advanced"]] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = _require_admin,
    db: Session = Depends(get_db),
) -> dict:
    """List persisted evaluation run history (admin only)."""
    service = EvaluationService(db)
    runs: List[dict] = service.list_runs(
        dataset_name=dataset_name,
        retrieval_mode=retrieval_mode,
        limit=limit,
    )
    return {"runs": runs}


@router.get("/runs/{run_id}")
def get_evaluation_run_detail(
    run_id: int,
    current_user: User = _require_admin,
    db: Session = Depends(get_db),
) -> dict:
    """Inspect a single persisted evaluation run including per-question failures."""
    service = EvaluationService(db)
    run = service.get_run(run_id)
    if not run:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation run not found",
        )
    return run


@router.get("/compare")
def compare_persisted_runs(
    baseline_id: int = Query(..., ge=1),
    advanced_id: int = Query(..., ge=1),
    current_user: User = _require_admin,
    db: Session = Depends(get_db),
) -> dict:
    """Compare two previously persisted evaluation runs (admin only)."""
    service = EvaluationService(db)
    result = service.compare_existing(baseline_id=baseline_id, advanced_id=advanced_id)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both evaluation runs were not found",
        )
    return result
