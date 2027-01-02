from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    Integer,
    String,
    Enum,
    DateTime,
    Text,
    Index,
    ForeignKey,
)
from sqlalchemy.orm import relationship

from app.core.db import Base
from app.core.enums import TicketPriority, TicketStatus


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_number = Column(String(50), unique=True, nullable=False, index=True)
    conversation_id = Column(
        Integer, ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    order_code = Column(String(40), nullable=True, index=True)
    customer_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_agent_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    category = Column(String(100), nullable=True)  # e.g., "returns", "payments", "shipping"
    priority = Column(
        Enum(TicketPriority, native_enum=False),
        default=TicketPriority.normal,
        nullable=False,
    )
    status = Column(
        Enum(TicketStatus, native_enum=False),
        default=TicketStatus.open,
        nullable=False,
    )
    subject = Column(String(500), nullable=False)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utc_now)
    updated_at = Column(DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)
    resolved_at = Column(DateTime, nullable=True)

    # Relationships
    customer = relationship("User", back_populates="tickets", foreign_keys=[customer_id])
    conversation = relationship("Conversation", back_populates="tickets")
    agent = relationship(
        "User", back_populates="assigned_tickets", foreign_keys=[assigned_agent_id]
    )
    comments = relationship(
        "TicketComment", back_populates="ticket", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_tickets_priority_status", "priority", "status"),
    )

    def __repr__(self) -> str:
        return f"<Ticket id={self.id} number={self.ticket_number} status={self.status}>"