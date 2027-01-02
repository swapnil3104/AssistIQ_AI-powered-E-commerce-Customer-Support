"""Ticket service: manages the support ticket lifecycle.

Features:
- Ticket creation with unique ticket number generation
- Linking tickets to conversations and messages
- Customer ticket list/detail and status display
- Agent queue, assignment, comments, and status transitions
- Internal notes vs customer-visible replies separation
- Audit logging for all agent actions
- Authorization boundaries enforcement
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import case
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.core.audit import write_audit_log
from app.models import Conversation, Ticket, TicketComment, Message


def _enum_str(value: Any) -> str:
    return value.value if hasattr(value, "value") else str(value)


class TicketService:
    """Service managing the complete ticket lifecycle."""

    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------------------------------
    # Ticket Creation
    # ------------------------------------------------------------------

    def create_ticket(
        self,
        conversation_id: Optional[int],
        customer_id: int,
        category: str,
        priority: str = "normal",
        subject: Optional[str] = None,
        escalation_reason: Optional[str] = None,
        agent_id: Optional[int] = None,
        actor_role: str = "customer",
        order_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a new support ticket optionally linked to a conversation and order."""
        is_owner = True
        if conversation_id is not None:
            conversation = self.db.query(Conversation).filter(
                Conversation.id == conversation_id,
            ).first()

            if not conversation:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Conversation not found",
                )

            is_owner = conversation.user_id == customer_id
            is_privileged = actor_role in ("agent", "admin")
            if not is_owner and not is_privileged:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Not permitted to create a ticket for this conversation",
                )

        # Generate unique ticket number
        ticket_number = f"SUPPORT-{uuid.uuid4().hex[:8].upper()}"

        # Use provided subject or derive from conversation
        if not subject:
            if conversation_id is not None:
                last_msg = self.db.query(Message).filter(
                    Message.conversation_id == conversation_id
                ).order_by(Message.created_at.desc()).first()
                subject = last_msg.content[:80] if last_msg else "Support Request"
            else:
                subject = f"Support Request ({category})"

        # Create ticket
        ticket = Ticket(
            ticket_number=ticket_number,
            conversation_id=conversation_id,
            order_code=order_code,
            customer_id=customer_id,
            assigned_agent_id=agent_id,
            category=category,
            priority=priority,
            status="open",
            subject=subject,
            summary=escalation_reason,
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )

        self.db.add(ticket)
        self.db.commit()
        self.db.refresh(ticket)

        # Audit log: ticket creation
        self._audit_log(
            actor_id=customer_id,
            actor_role="customer" if is_owner else "agent",
            action="ticket_create",
            resource_type="ticket",
            resource_id=ticket.id,
            metadata_json={
                "ticket_number": ticket.ticket_number,
                "conversation_id": conversation_id,
                "order_code": order_code,
                "category": category,
                "priority": priority,
            },
        )

        # Add initial comment if escalation reason provided
        if escalation_reason:
            self.add_comment(
                ticket_id=ticket.id,
                author_id=customer_id,
                author_role="customer",
                body=escalation_reason,
                visibility="customer",
            )

        return {
            "id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "conversation_id": ticket.conversation_id,
            "order_code": ticket.order_code,
            "customer_id": ticket.customer_id,
            "assigned_agent_id": ticket.assigned_agent_id,
            "category": ticket.category,
            "priority": _enum_str(ticket.priority),
            "status": _enum_str(ticket.status),
            "subject": ticket.subject,
            "summary": ticket.summary,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        }

    # ------------------------------------------------------------------
    # Ticket Comments
    # ------------------------------------------------------------------

    def add_comment(
        self,
        ticket_id: int,
        author_id: int,
        author_role: str,
        body: str,
        visibility: str = "customer",
    ) -> Dict[str, Any]:
        """Add a comment to a ticket.

        Phase 6 features:
        - Visibility control: "customer" or "agent"
        - Internal notes (visibility="agent") never exposed to customers
        - Audit logging of comment addition
        - Authorization: comment author or agent can add

        Args:
            ticket_id: The ticket ID
            author_id: The author's user ID
            author_role: "customer" or "agent"
            body: Comment text
            visibility: "customer" or "agent"

        Returns:
            Created comment dict
        """
        # Check ticket exists
        ticket = self.db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found",
            )

        is_owner = author_id == ticket.customer_id
        is_privileged = author_role in ("agent", "admin")
        if not is_owner and not is_privileged:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not permitted to comment on this ticket",
            )

        # Determine visibility based on author role (customers can never post internal notes)
        if not is_privileged:
            vis = "customer"
        else:
            vis = visibility if visibility in ("customer", "agent") else "agent"

        comment = TicketComment(
            ticket_id=ticket_id,
            author_id=author_id,
            author_role=author_role,
            body=body,
            visibility=vis,
        )

        self.db.add(comment)
        self.db.commit()
        self.db.refresh(comment)

        # Audit log: comment addition
        self._audit_log(
            actor_id=author_id,
            actor_role=author_role,
            action="comment_add",
            resource_type="ticket_comment",
            resource_id=comment.id,
            metadata_json={
                "ticket_id": ticket_id,
                "visibility": vis,
            },
        )

        return {
            "id": comment.id,
            "ticket_id": comment.ticket_id,
            "author_id": comment.author_id,
            "author_role": comment.author_role,
            "body": comment.body,
            "visibility": comment.visibility,
            "created_at": comment.created_at.isoformat() if comment.created_at else None,
        }

    # ------------------------------------------------------------------
    # Ticket Status Transitions
    # ------------------------------------------------------------------

    def update_status(
        self,
        ticket_id: int,
        new_status: str,
        agent_id: int,
        comment_body: Optional[str] = None,
        actor_role: str = "agent",
    ) -> Dict[str, Any]:
        """Update ticket status with audit trail.

        Phase 6 supported statuses: open, in_progress, waiting_for_customer,
        resolved, closed

        Args:
            ticket_id: The ticket ID
            new_status: New status value
            agent_id: The agent ID making the change
            comment_body: Optional comment body for the transition

        Returns:
            Updated ticket dict
        """
        # Check ticket exists
        ticket = self.db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found",
            )

        # Validate status transition
        valid_statuses = ["open", "in_progress", "waiting_for_customer", "resolved", "closed"]
        if new_status not in valid_statuses:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid status. Must be one of: {', '.join(valid_statuses)}",
            )

        old_status = _enum_str(ticket.status)
        ticket.status = new_status
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        ticket.updated_at = now_utc

        # Track resolution time
        if new_status == "resolved" and old_status != "resolved":
            ticket.resolved_at = now_utc

        self.db.commit()
        self.db.refresh(ticket)

        # Audit log: status change
        self._audit_log(
            actor_id=agent_id,
            actor_role=actor_role,
            action="status_update",
            resource_type="ticket",
            resource_id=ticket.id,
            metadata_json={
                "old_status": old_status,
                "new_status": new_status,
            },
        )

        # Add comment if body provided
        if comment_body:
            self.add_comment(
                ticket_id=ticket_id,
                author_id=agent_id,
                author_role=actor_role,
                body=comment_body,
                visibility="agent",
            )

        return {
            "id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "status": _enum_str(ticket.status),
            "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
        }

    def assign_ticket(
        self,
        ticket_id: int,
        assigned_agent_id: int,
        actor_id: int,
        actor_role: str = "agent",
    ) -> Dict[str, Any]:
        """Assign a ticket to a support agent with audit logging."""
        ticket = self.db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found",
            )
        old_agent = ticket.assigned_agent_id
        ticket.assigned_agent_id = assigned_agent_id
        ticket.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        if _enum_str(ticket.status) == "open":
            ticket.status = "in_progress"
        self.db.commit()
        self.db.refresh(ticket)
        self._audit_log(
            actor_id=actor_id,
            actor_role=actor_role,
            action="ticket_assign",
            resource_type="ticket",
            resource_id=ticket.id,
            metadata_json={
                "old_agent_id": old_agent,
                "new_agent_id": assigned_agent_id,
            },
        )
        return {
            "id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "assigned_agent_id": ticket.assigned_agent_id,
            "status": _enum_str(ticket.status),
            "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
        }

    # ------------------------------------------------------------------
    # Ticket Listing and Detail
    # ------------------------------------------------------------------

    def get_tickets_by_customer(
        self,
        customer_id: int,
        status_filter: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Get tickets for a specific customer.

        Phase 6 features:
        - Status filtering optional
        - Limit for pagination support
        - Returns only tickets owned by this customer

        Args:
            customer_id: The customer/user ID
            status_filter: Optional status filter
            limit: Maximum tickets to return

        Returns:
            List of ticket dicts
        """
        query = self.db.query(Ticket).filter(Ticket.customer_id == customer_id)

        if status_filter:
            query = query.filter(Ticket.status == status_filter)

        tickets = query.order_by(Ticket.created_at.desc()).limit(limit).all()

        return [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "subject": t.subject,
                "summary": t.summary,
                "category": t.category,
                "priority": _enum_str(t.priority),
                "status": _enum_str(t.status),
                "conversation_id": t.conversation_id,
                "order_code": t.order_code,
                "assigned_agent_id": t.assigned_agent_id,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None,
                "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
            }
            for t in tickets
        ]

    def get_ticket_detail(
        self,
        ticket_id: int,
        viewer_role: str,
        viewer_id: int,
    ) -> Dict[str, Any]:
        """Get ticket detail with visibility rules.

        Phase 6 features:
        - Internal notes (visibility="agent") never exposed to customers
        - Customer-visible replies only
        - Ownership check
        - Full comment history with visibility filtering

        Args:
            ticket_id: The ticket ID
            viewer_role: "customer" or "agent"
            viewer_id: The viewing user's ID

        Returns:
            Ticket detail dict with appropriate visibility
        """
        # Check ticket exists
        ticket = self.db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Ticket not found",
            )

        # Authorization check: prevent IDOR on ticket details
        is_privileged = viewer_role in ("agent", "admin")
        is_owner = viewer_id == ticket.customer_id
        if not is_privileged and not is_owner:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not permitted to view this ticket",
            )

        # Get all comments for the ticket
        comments = self.db.query(TicketComment).filter(
            TicketComment.ticket_id == ticket_id
        ).order_by(TicketComment.created_at.asc()).all()

        # Filter comments based on viewer role
        # Internal notes (visibility="agent") are strictly restricted to agents and admins
        visible_comments = []
        for c in comments:
            if c.visibility == "customer" or (c.visibility == "agent" and is_privileged):
                visible_comments.append({
                    "id": c.id,
                    "author_role": c.author_role,
                    "body": c.body,
                    "visibility": c.visibility,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                })

        return {
            "id": ticket.id,
            "ticket_number": ticket.ticket_number,
            "subject": ticket.subject,
            "summary": ticket.summary,
            "category": ticket.category,
            "priority": _enum_str(ticket.priority),
            "status": _enum_str(ticket.status),
            "conversation_id": ticket.conversation_id,
            "order_code": ticket.order_code,
            "customer_id": ticket.customer_id,
            "assigned_agent_id": ticket.assigned_agent_id,
            "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
            "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
            "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
            "comments": visible_comments,
            "comment_count": len(visible_comments),
        }

    # ------------------------------------------------------------------
    # Audit Logging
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
        """Add an audit log entry.

        Phase 6 features:
        - Immutable audit trail of all agent actions
        - Standardized metadata format
        - No sensitive data logged (redacted if present)
        - Linked to ticket/conversation for traceability

        Args:
            actor_id: The user ID performing the action
            actor_role: The user's role (customer/agent/admin)
            action: The action type (create, update, comment, etc.)
            resource_type: The type of resource affected
            resource_id: The ID of the resource affected
            metadata_json: Additional context (redacted for PII)
        """
        write_audit_log(
            db=self.db,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata=metadata_json,
        )

    # ------------------------------------------------------------------
    # Agent Queue
    # ------------------------------------------------------------------

    def get_agent_queue(
        self,
        assignee_id: Optional[int] = None,
        status_filter: Optional[str] = None,
        priority_filter: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        """Get tickets for the agent queue ordered in SQL with pagination."""
        query = self.db.query(Ticket)

        if assignee_id is not None:
            query = query.filter(Ticket.assigned_agent_id == assignee_id)

        if status_filter:
            query = query.filter(Ticket.status == status_filter)

        if priority_filter:
            query = query.filter(Ticket.priority == priority_filter)

        priority_rank = case(
            (Ticket.priority == "urgent", 0),
            (Ticket.priority == "high", 1),
            (Ticket.priority == "normal", 2),
            (Ticket.priority == "low", 3),
            else_=99,
        )

        tickets = (
            query.order_by(priority_rank.asc(), Ticket.created_at.asc())
            .offset(offset)
            .limit(limit)
            .all()
        )

        return [
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "subject": t.subject,
                "summary": t.summary,
                "category": t.category,
                "priority": _enum_str(t.priority),
                "status": _enum_str(t.status),
                "assigned_agent_id": t.assigned_agent_id,
                "customer_id": t.customer_id,
                "conversation_id": t.conversation_id,
                "order_code": t.order_code,
                "created_at": t.created_at.isoformat() if t.created_at else None,
                "updated_at": t.updated_at.isoformat() if t.updated_at else None,
            }
            for t in tickets
        ]