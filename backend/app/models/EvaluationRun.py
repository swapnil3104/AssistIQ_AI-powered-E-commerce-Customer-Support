"""SQLAlchemy model for persisting RAG evaluation runs and failure traces."""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String

from app.core.db import Base


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(160), nullable=False)
    dataset_name = Column(String(100), nullable=False, index=True)
    dataset_version = Column(String(50), nullable=False)
    dataset_checksum = Column(String(64), nullable=False)
    corpus_checksum = Column(String(64), nullable=False)
    retrieval_mode = Column(String(32), nullable=False, index=True)
    config_json = Column(JSON, nullable=False)
    config_hash = Column(String(32), nullable=False, index=True)
    model_name = Column(String(120), nullable=False)
    prompt_version = Column(String(80), nullable=False)
    index_version = Column(String(80), nullable=False)
    evaluator_backend = Column(String(64), nullable=False)
    metrics_json = Column(JSON, nullable=False)
    results_json = Column(JSON, nullable=False)
    comparison_of_id = Column(Integer, ForeignKey("evaluation_runs.id"), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    status = Column(String(32), nullable=False, default="completed")
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def to_summary_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "dataset_name": self.dataset_name,
            "dataset_version": self.dataset_version,
            "dataset_checksum": self.dataset_checksum,
            "corpus_checksum": self.corpus_checksum,
            "retrieval_mode": self.retrieval_mode,
            "config": self.config_json,
            "config_hash": self.config_hash,
            "model_name": self.model_name,
            "prompt_version": self.prompt_version,
            "index_version": self.index_version,
            "evaluator_backend": self.evaluator_backend,
            "metrics": self.metrics_json,
            "comparison_of_id": self.comparison_of_id,
            "created_by": self.created_by,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def to_detail_dict(self) -> dict:
        data = self.to_summary_dict()
        data["results"] = self.results_json
        return data
