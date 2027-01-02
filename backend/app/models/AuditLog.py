from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    Text,
    Index,
)

from app.core.db import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, nullable=False, index=True)
    actor_role = Column(String(50), nullable=False)  # customer, agent, admin
    action = Column(String(100), nullable=False)  # e.g., "login", "ticket_create", "document_upload
    resource_type = Column(String(50), nullable=True)  # e.g., "user", "ticket", "document"
    resource_id = Column(Integer, nullable=True)
    metadata_json = Column(Text, nullable=True)  # additional context
    created_at = Column(DateTime, nullable=False, default=_utc_now)

    __table_args__ = (
        Index("ix_audit_logs_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<AuditLog id={self.id} actor={self.actor_role} action={self.action}>"