"""Admin dashboard routes: observable metrics and inspection screens.

Phase 7 features:
- Aggregate metrics without exposing unauthorized customer data
- Date/status/category filters for all metric views
- Common intent extraction from unanswered questions
- Conversation, ticket, escalation, and document metrics
- Metrics with sample counts and clear definitions
"""

from datetime import datetime
from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.core.commerce_db import get_commerce_db
from app.core.db import get_db
from app.core.security import get_current_user, require_role
from app.models import User, Conversation, Message, AuditLog
from app.models.commerce import CustomerProfile, Order, Refund
from app.services.feedback_service import FeedbackService, get_feedback_service

router = APIRouter(prefix="/admin", tags=["admin"])
_require_admin = Depends(require_role(["admin"]))


class FeedbackCreateRequest(BaseModel):
    message_id: int = Field(..., ge=1)
    rating: Literal["helpful", "not_helpful"]
    comment: Optional[str] = Field(default=None, max_length=2000)


def _parse_iso_date(date_str: str, param_name: str):
    """Validate and parse YYYY-MM-DD query parameters."""
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {param_name} format. Expected YYYY-MM-DD.",
        ) from exc


# ===================================================================
# Feedback Routes
# ===================================================================

@router.post("/feedback")
def submit_feedback(
    payload: FeedbackCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    service: FeedbackService = Depends(get_feedback_service),
):
    """Submit helpful/not-helpful feedback on an answer.

    Customers can rate answers on their own conversations.
    Admins can submit feedback on any message.
    """
    from app.models import Message
    message = db.query(Message).filter(Message.id == payload.message_id).first()
    if not message:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Message not found",
        )

    is_admin = current_user.role == "admin"
    is_owner = message.conversation.user_id == current_user.id

    if not is_admin and not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not permitted to feedback on this message",
        )

    feedback = service.submit_feedback(
        message_id=payload.message_id,
        user_id=current_user.id,
        rating=payload.rating,
        comment=payload.comment,
        is_admin=is_admin,
    )

    return feedback


# ===================================================================
# Dashboard Metrics Routes (Admin Only)
# ===================================================================

@router.get("/metrics", response_model=Dict[str, Any])
def get_dashboard_metrics(
    user_id: Optional[int] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    status_filter: Optional[str] = None,
    category_filter: Optional[str] = None,
    current_user: User = _require_admin,
    service: FeedbackService = Depends(get_feedback_service),
):
    """Get aggregate dashboard metrics for admin overview (admin only)."""
    if date_start:
        _parse_iso_date(date_start, "date_start")
    if date_end:
        _parse_iso_date(date_end, "date_end")

    metrics = service.get_dashboard_metrics(
        user_id=user_id,
        date_start=date_start,
        date_end=date_end,
        status_filter=status_filter,
        category_filter=category_filter,
    )

    return metrics


@router.get("/metrics/conversations")
def get_conversation_metrics(
    user_id: Optional[int] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = _require_admin,
):
    """Get detailed conversation metrics (admin only)."""
    conv_query = db.query(Conversation)
    if user_id is not None:
        conv_query = conv_query.filter(Conversation.user_id == user_id)

    if date_start:
        start_obj = _parse_iso_date(date_start, "date_start")
        conv_query = conv_query.filter(Conversation.created_at >= start_obj)

    if date_end:
        end_obj = datetime.combine(
            _parse_iso_date(date_end, "date_end"),
            datetime.max.time(),
        )
        conv_query = conv_query.filter(Conversation.created_at <= end_obj)

    total = conv_query.count()
    active = conv_query.filter(Conversation.status == "active").count()
    archived = conv_query.filter(Conversation.status == "archived").count()

    return {
        "total": total,
        "active": active,
        "archived": archived,
    }


@router.get("/metrics/tickets")
def get_ticket_metrics(
    user_id: Optional[int] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    status_filter: Optional[str] = None,
    category_filter: Optional[str] = None,
    current_user: User = _require_admin,
    service: FeedbackService = Depends(get_feedback_service),
):
    """Get detailed ticket metrics (admin only)."""
    if date_start:
        _parse_iso_date(date_start, "date_start")
    if date_end:
        _parse_iso_date(date_end, "date_end")

    metrics = service.get_dashboard_metrics(
        user_id=user_id,
        date_start=date_start,
        date_end=date_end,
        status_filter=status_filter,
        category_filter=category_filter,
    )

    if "by_priority" not in metrics.get("tickets", {}):
        metrics["tickets"]["by_priority"] = {
            "urgent": 0, "high": 0, "normal": 0, "low": 0
        }

    return metrics["tickets"]


@router.get("/metrics/feedback")
def get_feedback_metrics(
    user_id: Optional[int] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    current_user: User = _require_admin,
    service: FeedbackService = Depends(get_feedback_service),
):
    """Get feedback metrics from the dashboard (admin only)."""
    if date_start:
        _parse_iso_date(date_start, "date_start")
    if date_end:
        _parse_iso_date(date_end, "date_end")

    metrics = service.get_dashboard_metrics(
        user_id=user_id,
        date_start=date_start,
        date_end=date_end,
    )

    return {
        "feedback": metrics.get("feedback", {}),
        "unanswered_questions": metrics.get("unanswered_questions", {}),
    }


@router.get("/metrics/audit")
def get_audit_metrics(
    user_id: Optional[int] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = _require_admin,
) -> Dict[str, Any]:
    """Get audit log metrics (admin only)."""
    query = db.query(AuditLog)

    if user_id is not None:
        query = query.filter(AuditLog.actor_id == user_id)

    if date_start:
        start_obj = _parse_iso_date(date_start, "date_start")
        query = query.filter(AuditLog.created_at >= start_obj)

    if date_end:
        end_obj = datetime.combine(
            _parse_iso_date(date_end, "date_end"),
            datetime.max.time(),
        )
        query = query.filter(AuditLog.created_at <= end_obj)

    total = query.count()

    action_counts: Dict[str, int] = {}
    for row in query.with_entities(AuditLog.action, func.count(AuditLog.action)).group_by(AuditLog.action).all():
        action_counts[row[0]] = row[1]

    return {
        "total_actions": total,
        "by_action": action_counts,
    }


# ===================================================================
# Common Intent Views (Admin Only)
# ===================================================================

@router.get("/intents/common")
def get_common_ints(
    user_id: Optional[int] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    limit: int = Query(10, ge=1, le=100),
    current_user: User = _require_admin,
    service: FeedbackService = Depends(get_feedback_service),
):
    """Get common question patterns from unanswered inquiries (admin only)."""
    if date_start:
        _parse_iso_date(date_start, "date_start")
    if date_end:
        _parse_iso_date(date_end, "date_end")

    metrics = service.get_dashboard_metrics(
        user_id=user_id,
        date_start=date_start,
        date_end=date_end,
    )

    common_ints = metrics.get("unanswered_questions", {}).get("common_intents", [])
    return {"common_intents": common_ints[:limit]}


@router.get("/intents/unanswered")
def get_unanswered_count(
    user_id: Optional[int] = None,
    date_start: Optional[str] = None,
    date_end: Optional[str] = None,
    current_user: User = _require_admin,
    service: FeedbackService = Depends(get_feedback_service),
):
    """Get count of unanswered questions (admin only)."""
    if date_start:
        _parse_iso_date(date_start, "date_start")
    if date_end:
        _parse_iso_date(date_end, "date_end")

    metrics = service.get_dashboard_metrics(
        user_id=user_id,
        date_start=date_start,
        date_end=date_end,
    )

    unanswered = metrics.get("unanswered_questions", {})
    return {
        "unidentified_count": unanswered.get("unidentified_count", 0),
        "not_helpful_count": unanswered.get("not_helpful_count", 0),
    }


# ===================================================================
# Conversations & Demo Commerce Admin Views (Admin Only)
# ===================================================================

@router.get("/conversations")
def list_admin_conversations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = _require_admin,
):
    """List recent customer conversations for admin inspection (admin only)."""
    query = db.query(Conversation).join(User, Conversation.user_id == User.id)
    if status_filter:
        query = query.filter(Conversation.status == status_filter)
    conversations = query.order_by(Conversation.created_at.desc()).limit(limit).all()

    conv_ids = [c.id for c in conversations]
    msg_counts: Dict[int, int] = {}
    last_msg_map: Dict[int, datetime] = {}
    if conv_ids:
        rows = (
            db.query(
                Message.conversation_id,
                func.count(Message.id),
                func.max(Message.created_at),
            )
            .filter(Message.conversation_id.in_(conv_ids))
            .group_by(Message.conversation_id)
            .all()
        )
        for cid, cnt, last_dt in rows:
            msg_counts[cid] = cnt
            last_msg_map[cid] = last_dt

    user_ids = {c.user_id for c in conversations}
    users_by_id = {}
    if user_ids:
        for u in db.query(User).filter(User.id.in_(user_ids)).all():
            users_by_id[u.id] = u

    items = []
    for c in conversations:
        u = users_by_id.get(c.user_id)
        last_at = last_msg_map.get(c.id)
        items.append(
            {
                "id": c.id,
                "user_id": c.user_id,
                "username": u.username if u else f"user-{c.user_id}",
                "email": u.email if u else None,
                "order_code": c.order_code,
                "status": c.status,
                "message_count": msg_counts.get(c.id, 0),
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "last_message_at": last_at.isoformat() if last_at else None,
            }
        )
    return {"conversations": items, "count": len(items)}


@router.get("/commerce/overview")
def get_commerce_overview(
    current_user: User = _require_admin,
    commerce_db: Session = Depends(get_commerce_db),
):
    """Aggregate metrics from the isolated demo commerce database (admin only)."""
    total_customers = commerce_db.query(CustomerProfile).count()
    orders = commerce_db.query(Order).all()
    refunds = commerce_db.query(Refund).all()

    orders_by_status: Dict[str, int] = {}
    delayed_orders = 0
    total_gmv = 0.0
    for o in orders:
        orders_by_status[o.status] = orders_by_status.get(o.status, 0) + 1
        if o.is_delayed:
            delayed_orders += 1
        total_gmv += float(o.total_amount or 0)

    refunds_by_status: Dict[str, int] = {}
    total_refund_amount = 0.0
    for r in refunds:
        refunds_by_status[r.status] = refunds_by_status.get(r.status, 0) + 1
        total_refund_amount += float(r.amount or 0)

    return {
        "total_customers": total_customers,
        "total_orders": len(orders),
        "delayed_orders": delayed_orders,
        "total_gmv": round(total_gmv, 2),
        "orders_by_status": orders_by_status,
        "total_refunds": len(refunds),
        "total_refund_amount": round(total_refund_amount, 2),
        "refunds_by_status": refunds_by_status,
        "is_demo_data": True,
    }


@router.get("/commerce/customers")
def list_commerce_customers(
    limit: int = Query(100, ge=1, le=200),
    current_user: User = _require_admin,
    commerce_db: Session = Depends(get_commerce_db),
):
    """List demo commerce customers with order and refund counts (admin only)."""
    profiles = (
        commerce_db.query(CustomerProfile)
        .order_by(CustomerProfile.customer_code.asc())
        .limit(limit)
        .all()
    )
    order_counts = dict(
        commerce_db.query(Order.customer_id, func.count(Order.id))
        .group_by(Order.customer_id)
        .all()
    )
    refund_counts = dict(
        commerce_db.query(Refund.customer_id, func.count(Refund.id))
        .group_by(Refund.customer_id)
        .all()
    )
    return {
        "customers": [
            {
                "id": p.id,
                "customer_code": p.customer_code,
                "username": p.auth_username,
                "full_name": p.full_name,
                "email": p.email,
                "phone": p.phone,
                "city": p.city,
                "state": p.state,
                "pincode": p.pincode,
                "membership_tier": p.membership_tier,
                "wallet_balance": round(float(p.wallet_balance or 0), 2),
                "orders_count": order_counts.get(p.id, 0),
                "refunds_count": refund_counts.get(p.id, 0),
                "created_at": p.created_at.isoformat() if p.created_at else None,
            }
            for p in profiles
        ],
        "count": len(profiles),
        "is_demo_data": True,
    }


@router.get("/commerce/refunds")
def list_commerce_refunds(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(100, ge=1, le=200),
    current_user: User = _require_admin,
    commerce_db: Session = Depends(get_commerce_db),
):
    """List demo refund requests and complaints across all customers (admin only)."""
    query = commerce_db.query(Refund).options(
        joinedload(Refund.order),
        joinedload(Refund.customer),
    )
    if status_filter:
        query = query.filter(Refund.status == status_filter)
    refunds = query.order_by(Refund.created_at.desc()).limit(limit).all()
    return {
        "refunds": [
            {
                "id": r.id,
                "refund_code": r.refund_code,
                "order_code": r.order.order_code if r.order else None,
                "customer_code": r.customer.customer_code if r.customer else None,
                "customer_name": r.customer.full_name if r.customer else None,
                "payment_method": r.payment_method,
                "amount": round(float(r.amount or 0), 2),
                "reason": r.reason,
                "status": r.status,
                "estimated_completion_at": (
                    r.estimated_completion_at.isoformat() if r.estimated_completion_at else None
                ),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in refunds
        ],
        "count": len(refunds),
        "is_demo_data": True,
    }