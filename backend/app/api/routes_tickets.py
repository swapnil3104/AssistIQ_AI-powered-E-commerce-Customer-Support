"""Support ticket and agent queue API routes wrapping TicketService."""

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.api.routes_commerce import serialize_order
from app.core.commerce_db import get_commerce_db
from app.core.db import get_db
from app.core.security import get_current_user, require_role
from app.models import User
from app.models.commerce import Order
from app.services.ticket_service import TicketService

router = APIRouter(tags=["tickets"])
_require_agent = Depends(require_role(["agent", "admin"]))


class TicketCreateRequest(BaseModel):
    conversation_id: Optional[int] = Field(default=None, ge=1)
    order_code: Optional[str] = Field(default=None, max_length=40)
    category: str = Field(..., min_length=2, max_length=100)
    priority: Literal["low", "normal", "high", "urgent"] = "normal"
    subject: Optional[str] = Field(default=None, max_length=500)
    description: Optional[str] = Field(default=None, max_length=2000)


class TicketCommentRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)
    visibility: Literal["customer", "agent"] = "customer"


class AgentTicketUpdateRequest(BaseModel):
    status: Optional[
        Literal["open", "in_progress", "waiting_for_customer", "resolved", "closed"]
    ] = None
    assigned_agent_id: Optional[int] = Field(default=None, ge=1)
    note: Optional[str] = Field(default=None, max_length=2000)


@router.post("/tickets", status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a real support ticket linked to the authenticated customer."""
    service = TicketService(db)
    return service.create_ticket(
        conversation_id=payload.conversation_id,
        customer_id=current_user.id,
        category=payload.category.strip(),
        priority=payload.priority,
        subject=payload.subject.strip() if payload.subject else None,
        escalation_reason=payload.description.strip() if payload.description else None,
        actor_role=current_user.role,
        order_code=payload.order_code.strip() if payload.order_code else None,
    )


@router.get("/tickets")
def list_my_tickets(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List support tickets owned by the authenticated customer."""
    service = TicketService(db)
    tickets = service.get_tickets_by_customer(
        customer_id=current_user.id,
        status_filter=status_filter,
        limit=limit,
    )
    return {"tickets": tickets, "count": len(tickets)}


@router.get("/tickets/{ticket_id}")
def get_ticket_detail(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get ticket detail with strict ownership and internal-note visibility enforcement."""
    service = TicketService(db)
    return service.get_ticket_detail(
        ticket_id=ticket_id,
        viewer_role=current_user.role,
        viewer_id=current_user.id,
    )


@router.post("/tickets/{ticket_id}/comments", status_code=status.HTTP_201_CREATED)
def add_ticket_comment(
    ticket_id: int,
    payload: TicketCommentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Add a customer reply or (for agents/admins) an internal note."""
    service = TicketService(db)
    return service.add_comment(
        ticket_id=ticket_id,
        author_id=current_user.id,
        author_role=current_user.role,
        body=payload.body.strip(),
        visibility=payload.visibility,
    )


@router.get("/agent/agents", dependencies=[_require_agent])
def list_support_agents(
    db: Session = Depends(get_db),
):
    """List support agents and admins available for ticket assignment."""
    users = (
        db.query(User)
        .filter(User.role.in_(["agent", "admin"]), User.is_active.is_(True))
        .order_by(User.role.asc(), User.username.asc())
        .all()
    )
    return {
        "agents": [
            {
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "role": u.role,
            }
            for u in users
        ]
    }


@router.get("/agent/orders/{order_code}", dependencies=[_require_agent])
def get_order_for_agent(
    order_code: str,
    commerce_db: Session = Depends(get_commerce_db),
):
    """Allow support agents and admins to inspect an order attached to a ticket."""
    order = (
        commerce_db.query(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.delivery),
            joinedload(Order.payments),
            joinedload(Order.refunds),
            joinedload(Order.customer),
        )
        .filter(Order.order_code == order_code.strip())
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    data = serialize_order(order)
    if order.customer:
        data["customer"] = {
            "customer_code": order.customer.customer_code,
            "full_name": order.customer.full_name,
            "email": order.customer.email,
            "phone": order.customer.phone,
            "city": order.customer.city,
            "state": order.customer.state,
        }
    return data


@router.get("/agent/tickets", dependencies=[_require_agent])
def list_agent_queue(
    assignee_id: Optional[int] = Query(default=None, ge=1),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    priority_filter: Optional[str] = Query(default=None, alias="priority"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Agent/Admin queue listing prioritized support tickets."""
    service = TicketService(db)
    tickets = service.get_agent_queue(
        assignee_id=assignee_id,
        status_filter=status_filter,
        priority_filter=priority_filter,
        limit=limit,
        offset=offset,
    )
    return {"tickets": tickets, "count": len(tickets)}


@router.patch("/agent/tickets/{ticket_id}", dependencies=[_require_agent])
def update_agent_ticket(
    ticket_id: int,
    payload: AgentTicketUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Assign a ticket or update its status (agent/admin only, audit logged)."""
    service = TicketService(db)
    result = None
    if payload.assigned_agent_id is not None:
        result = service.assign_ticket(
            ticket_id=ticket_id,
            assigned_agent_id=payload.assigned_agent_id,
            actor_id=current_user.id,
            actor_role=current_user.role,
        )
    if payload.status is not None:
        result = service.update_status(
            ticket_id=ticket_id,
            new_status=payload.status,
            agent_id=current_user.id,
            comment_body=payload.note.strip() if payload.note else None,
            actor_role=current_user.role,
        )
    if result is None:
        return service.get_ticket_detail(
            ticket_id=ticket_id,
            viewer_role=current_user.role,
            viewer_id=current_user.id,
        )
    return result
