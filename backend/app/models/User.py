from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    Index,
    func,
)
from sqlalchemy.orm import relationship

from app.core.db import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="customer", nullable=False)  # customer, agent, admin
    is_active = Column(Boolean, default=True, nullable=False)
    is_superuser = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utc_now)
    updated_at = Column(DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    # Relationships with explicit primaryjoin to avoid ambiguous FK errors in SQLAlchemy 2.0
    conversations = relationship(
        "Conversation",
        back_populates="owner",
        cascade="all, delete-orphan",
        primaryjoin="User.id == Conversation.user_id",
    )
    tickets = relationship(
        "Ticket",
        back_populates="customer",
        cascade="all, delete-orphan",
        primaryjoin="User.id == Ticket.customer_id",
    )
    feedback = relationship(
        "Feedback",
        back_populates="user",
        cascade="all, delete-orphan",
        primaryjoin="User.id == Feedback.user_id",
    )
    audit_logs = relationship(
        "AuditLog",
        primaryjoin="User.id == foreign(AuditLog.actor_id)",
        viewonly=True,
    )
    uploaded_documents = relationship(
        "Document",
        back_populates="uploader",
        foreign_keys="Document.uploaded_by",
    )
    assigned_tickets = relationship(
        "Ticket",
        back_populates="agent",
        foreign_keys="Ticket.assigned_agent_id",
    )
    ticket_comments = relationship(
        "TicketComment",
        back_populates="author",
        foreign_keys="TicketComment.author_id",
    )

    # Unique indexes with case-insensitive collation
    __table_args__ = (
        Index("ix_users_email_lower", func.lower(email), unique=True),
        Index("ix_users_username_lower", func.lower(username), unique=True),
    )

    def __repr__(self) -> str:
        return f"<User username={self.username} role={self.role}>"

    @property
    def is_customer(self) -> bool:
        return self.role == "customer"

    @property
    def is_agent(self) -> bool:
        return self.role == "agent"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"