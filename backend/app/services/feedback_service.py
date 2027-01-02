"""Feedback service: manages helpful/not-helpful feedback and admin dashboards.

Features:
- Customer feedback on answers (helpful/not-helpful with optional comment)
- Aggregate dashboard APIs (conversations, tickets, escalations, documents)
- Common intent extraction from unanswered questions
- Date/status/category filters for all metric views
- Metrics with sample counts and clear definitions
- No unauthorized customer data exposure
"""

import re
from typing import Any, Dict, List, Optional

from fastapi import Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.audit import write_audit_log
from app.core.db import get_db
from app.models import Feedback, Message, Conversation, Ticket, AuditLog


class FeedbackService:
    """Service managing customer feedback and admin dashboards."""

    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------
    # Customer Feedback
    # ------------------------------------------------------------------

    def submit_feedback(
        self,
        message_id: int,
        user_id: int,
        rating: str,  # "helpful" or "not_helpful"
        comment: Optional[str] = None,
        is_admin: bool = False,
    ) -> Dict[str, Any]:
        """Submit helpful/not-helpful feedback on an answer.

        Phase 7 features:
        - Links feedback to specific message
        - User who provided feedback (can be None for anonymous)
        - Optional comment field
        - Rating validation (helpful/not_helpful only)
        - Audit logging

        Args:
            message_id: The message ID being rated
            user_id: The user ID (None for anonymous feedback)
            rating: "helpful" or "not_helpful"
            comment: Optional comment text

        Returns:
            Created feedback dict
        """
        # Validate rating
        if rating not in ("helpful", "not_helpful"):
            raise ValueError("Rating must be 'helpful' or 'not_helpful'")

        # Check message exists
        message = self.db.query(Message).filter(Message.id == message_id).first()
        if not message:
            raise ValueError("Message not found")

        # Check user owns the conversation this message belongs to (unless admin)
        conversation = self.db.query(Conversation).filter(
            Conversation.id == message.conversation_id,
            Conversation.user_id == user_id,
        ).first()

        if not conversation and not is_admin:
            raise PermissionError("Not permitted to submit feedback on this message")

        # Create feedback
        feedback = Feedback(
            message_id=message_id,
            user_id=user_id,
            rating=rating,
            comment=comment,
        )

        self.db.add(feedback)
        self.db.commit()
        self.db.refresh(feedback)

        # Audit log: feedback submission
        self._audit_log(
            actor_id=user_id if user_id else 0,
            actor_role="customer" if user_id else "anonymous",
            action="feedback_submit",
            resource_type="feedback",
            resource_id=feedback.id,
            metadata_json={
                "message_id": message_id,
                "rating": rating,
            },
        )

        return {
            "id": feedback.id,
            "message_id": feedback.message_id,
            "user_id": feedback.user_id,
            "rating": feedback.rating,
            "comment": feedback.comment,
            "created_at": feedback.created_at.isoformat() if feedback.created_at else None,
        }

    # ------------------------------------------------------------------
    # Aggregate Dashboard APIs
    # ------------------------------------------------------------------

    def get_dashboard_metrics(
        self,
        user_id: Optional[int] = None,
        date_start: Optional[str] = None,
        date_end: Optional[str] = None,
        status_filter: Optional[str] = None,
        category_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Get aggregate dashboard metrics for admin overview.

        Phase 7 features:
        - Conversation, ticket, escalation, and document metrics
        - Optional filters by user, date range, status, category
        - Sample counts with clear definitions
        - No unauthorized customer data exposure
        - All metrics derived from existing database fields

        Args:
            user_id: Optional user ID filter (admin only or specific user)
            date_start: Optional start date (ISO format YYYY-MM-DD)
            date_end: Optional end date (ISO format YYYY-MM-DD)
            status_filter: Optional status filter (ticket statuses)
            category_filter: Optional category filter (ticket categories)

        Returns:
            Dashboard metrics dict
        """
        # Base queries
        conversation_query = self.db.query(Conversation)
        ticket_query = self.db.query(Ticket)
        feedback_query = self.db.query(Feedback)
        audit_query = self.db.query(AuditLog)

        # Apply user filter (admin sees all, specific user sees only their data)
        if user_id:
            conversation_query = conversation_query.filter(
                Conversation.user_id == user_id)
            ticket_query = ticket_query.filter(Ticket.customer_id == user_id)
            feedback_query = feedback_query.filter(Feedback.user_id == user_id)
            audit_query = audit_query.filter(AuditLog.actor_id == user_id)

        # Apply date filters
        if date_start:
            date_start_obj = self._parse_date(date_start)
            conversation_query = conversation_query.filter(
                Conversation.created_at >= date_start_obj)
            ticket_query = ticket_query.filter(Ticket.created_at >= date_start_obj)
            feedback_query = feedback_query.filter(Feedback.created_at >= date_start_obj)
            audit_query = audit_query.filter(AuditLog.created_at >= date_start_obj)

        if date_end:
            date_end_obj = self._parse_date(date_end)
            # End of day
            date_end_end = self._parse_date(date_end)
            from datetime import datetime, timedelta
            date_end_end = datetime.combine(date_end_end, datetime.max.time())
            conversation_query = conversation_query.filter(
                Conversation.created_at <= date_end_end)
            ticket_query = ticket_query.filter(Ticket.created_at <= date_end_end)
            feedback_query = feedback_query.filter(Feedback.created_at <= date_end_end)
            audit_query = audit_query.filter(AuditLog.created_at <= date_end_end)

        # Apply status filter (tickets)
        if status_filter:
            ticket_query = ticket_query.filter(Ticket.status == status_filter)

        # Apply category filter (tickets)
        if category_filter:
            ticket_query = ticket_query.filter(Ticket.category == category_filter)

        # ------------------------------------------------------------------
        # Conversation Metrics (single grouped query)
        # ------------------------------------------------------------------
        conv_status_counts = dict(
            conversation_query.with_entities(
                Conversation.status, func.count(Conversation.id)
            )
            .group_by(Conversation.status)
            .all()
        )
        total_conversations = sum(conv_status_counts.values())
        active_conversations = conv_status_counts.get("active", 0)
        archived_conversations = conv_status_counts.get("archived", 0)

        # ------------------------------------------------------------------
        # Ticket Metrics (grouped queries instead of 9+ separate COUNTs)
        # ------------------------------------------------------------------
        status_rows = (
            ticket_query.with_entities(Ticket.status, func.count(Ticket.id))
            .group_by(Ticket.status)
            .all()
        )
        tickets_by_status = {
            "open": 0,
            "in_progress": 0,
            "waiting_for_customer": 0,
            "resolved": 0,
            "closed": 0,
        }
        for raw_status, count in status_rows:
            key = raw_status.value if hasattr(raw_status, "value") else str(raw_status)
            tickets_by_status[key] = count

        priority_rows = (
            ticket_query.with_entities(Ticket.priority, func.count(Ticket.id))
            .group_by(Ticket.priority)
            .all()
        )
        tickets_by_priority = {"urgent": 0, "high": 0, "normal": 0, "low": 0}
        for raw_priority, count in priority_rows:
            key = raw_priority.value if hasattr(raw_priority, "value") else str(raw_priority)
            tickets_by_priority[key] = count

        total_tickets = sum(tickets_by_status.values())

        # ------------------------------------------------------------------
        # Escalation/Feedback Metrics (single grouped query)
        # ------------------------------------------------------------------
        feedback_counts = dict(
            feedback_query.with_entities(Feedback.rating, func.count(Feedback.id))
            .group_by(Feedback.rating)
            .all()
        )
        helpful_feedback = feedback_counts.get("helpful", 0)
        not_helpful_feedback = feedback_counts.get("not_helpful", 0)
        total_feedback = sum(feedback_counts.values())

        # Feedback rate = total feedback / total conversations (approx)
        feedback_rate = round((total_feedback / max(total_conversations, 1)) * 100, 2)

        # ------------------------------------------------------------------
        # Audit Metrics
        # ------------------------------------------------------------------
        total_audit_actions = audit_query.count()

        # ------------------------------------------------------------------
        # Unanswered/Common Intent Questions
        # ------------------------------------------------------------------
        # Find messages with no helpful feedback and no ticket creation
        # These represent questions the bot couldn't answer
        unanswered_messages = self.db.query(Message).outerjoin(
            Feedback, Message.id == Feedback.message_id
        ).filter(
            Feedback.message_id.is_(None)
        ).count()

        # Messages that received not_helpful feedback
        not_helpful_messages = self.db.query(Feedback.message_id,
                                             func.count(Feedback.message_id).label('msg_count')
                                             ).filter(
            Feedback.rating == "not_helpful"
        ).group_by(Feedback.message_id).all()

        common_intent_count = len(not_helpful_messages)

        return {
            "date_range": {
                "start": date_start,
                "end": date_end,
            },
            "conversations": {
                "total": total_conversations,
                "active": active_conversations,
                "archived": archived_conversations,
            },
            "tickets": {
                "total": total_tickets,
                "by_status": tickets_by_status,
                "by_priority": tickets_by_priority,
            },
            "feedback": {
                "total": total_feedback,
                "helpful": helpful_feedback,
                "not_helpful": not_helpful_feedback,
                "rate_percent": feedback_rate,
            },
            "audit": {
                "total_actions": total_audit_actions,
            },
            "unanswered_questions": {
                "unidentified_count": unanswered_messages,
                "not_helpful_count": common_intent_count,
                "common_intents": self._extract_common_intents(not_helpful_messages),
            },
        }

    def _extract_common_intents(
        self, not_helpful_messages: List
    ) -> List[Dict[str, Any]]:
        """Extract common question patterns from not-helpful feedback.

        Phase 7 features:
        - Groups by question pattern/intent
        - Returns top intents with sample counts
        - No PII exposure (uses message content snippets only)
        - Helps prioritize knowledge base additions

        Args:
            not_helpful_messages: List of (message_id, count) tuples

        Returns:
            List of common intent dicts with pattern and count
        """
        intent_counts: Dict[str, int] = {}

        # Get the actual messages to analyze
        if not_helpful_messages:
            message_ids = [m[0] for m in not_helpful_messages]
            messages = self.db.query(Message).filter(
                Message.id.in_(message_ids)
            ).all()

            for msg in messages:
                # Extract a simple pattern: first 50 chars lowercased, stripped
                pattern = msg.content.lower()[:50].strip()
                # Remove common words that don't help intent
                pattern = re.sub(r'\b(a|an|the|is|are|was|were|to|of|in|for|on)\b',
                                 '', pattern)
                pattern = pattern.strip()

                if pattern:
                    intent_counts[pattern] = intent_counts.get(pattern, 0) + 1

        # Sort by count descending and take top 10
        sorted_intents = sorted(intent_counts.items(), key=lambda x: x[1], reverse=True)
        return [
            {"pattern": pattern, "count": count}
            for pattern, count in sorted_intents[:10]
        ]

    def _parse_date(self, date_str: str) -> any:
        """Parse a date string in YYYY-MM-DD format."""
        from datetime import datetime
        try:
            return datetime.strptime(date_str, "%Y-%m-%d").date()
        except ValueError:
            return None

    # ------------------------------------------------------------------
    # Audit Logging (internal)
    # ------------------------------------------------------------------

    def _audit_log(
        self,
        actor_id: int,
        actor_role: str,
        action: str,
        resource_type: str,
        resource_id: int,
        metadata_json: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Add an audit log entry (internal method)."""
        write_audit_log(
            db=self.db,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata=metadata_json,
        )


# Convenience function for dependency injection
def get_feedback_service(db: Session = Depends(get_db)) -> FeedbackService:
    """Dependency: get feedback service instance."""
    return FeedbackService(db)