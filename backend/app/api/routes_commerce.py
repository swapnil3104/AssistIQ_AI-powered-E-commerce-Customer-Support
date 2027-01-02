"""Commerce demo API routes backed by the isolated commerce_demo.db database.

All customer-facing endpoints are strictly scoped to the authenticated user's
CustomerProfile (linked via auth_username == current_user.username).
All order cancellations and refunds are clearly flagged as simulated demo actions.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from app.core.commerce_db import get_commerce_db
from app.core.security import get_current_user
from app.models import User
from app.models.commerce import (
    CustomerProfile,
    Order,
    Refund,
)

router = APIRouter(prefix="/commerce", tags=["commerce"])

CANCELLABLE_STATUSES = {"Order Placed", "Preparing"}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_available_support_actions(order_status: str, is_delayed: bool = False) -> List[Dict[str, str]]:
    """Return status-aware contextual support options for an order."""
    if order_status == "Order Placed":
        return [
            {"id": "cancel_order", "label": "I want to cancel my order"},
            {"id": "order_delayed", "label": "My order is delayed"},
            {"id": "delivery_issue", "label": "I have an issue with delivery"},
            {"id": "payment_issue", "label": "Payment or refund question"},
        ]
    if order_status == "Preparing":
        actions = [
            {"id": "cancel_order", "label": "I want to cancel my order"},
            {"id": "order_delayed", "label": "My order is delayed"},
            {"id": "delivery_issue", "label": "I have an issue with delivery"},
        ]
        if is_delayed:
            actions.insert(0, {"id": "order_delayed", "label": "Why is my order delayed?"})
            # Deduplicate order_delayed
            seen = set()
            deduped = []
            for a in actions:
                if a["id"] not in seen:
                    seen.add(a["id"])
                    deduped.append(a)
            return deduped
        return actions
    if order_status == "Out for Delivery":
        return [
            {"id": "order_delayed", "label": "My order is delayed"},
            {"id": "order_not_arrived", "label": "My order has not arrived"},
            {"id": "delivery_issue", "label": "I have an issue with delivery"},
            {"id": "cancel_order", "label": "Can I cancel my order?"},
        ]
    if order_status == "Delivered":
        return [
            {"id": "missing_item", "label": "I received an incomplete order"},
            {"id": "wrong_item", "label": "I received the wrong item"},
            {"id": "product_quality", "label": "Product quality or damaged item"},
            {"id": "order_not_arrived", "label": "Marked delivered but not received"},
            {"id": "refund_status", "label": "Refund or payment question"},
        ]
    if order_status == "Refund Processing":
        return [
            {"id": "refund_status", "label": "Check my refund status"},
            {"id": "payment_issue", "label": "Refund not received yet"},
            {"id": "talk_to_support", "label": "Talk to a support agent"},
        ]
    if order_status == "Cancelled":
        return [
            {"id": "refund_status", "label": "Where is my refund?"},
            {"id": "payment_issue", "label": "Payment issue for cancelled order"},
            {"id": "talk_to_support", "label": "Talk to a support agent"},
        ]
    return [
        {"id": "delivery_issue", "label": "I have an issue with this order"},
        {"id": "refund_status", "label": "Refund or payment question"},
        {"id": "talk_to_support", "label": "Talk to a support agent"},
    ]


def serialize_refund(refund: Refund) -> Dict[str, Any]:
    return {
        "id": refund.id,
        "refund_code": refund.refund_code,
        "order_id": refund.order_id,
        "order_code": refund.order.order_code if refund.order else None,
        "payment_method": refund.payment_method,
        "amount": round(float(refund.amount), 2),
        "reason": refund.reason,
        "status": refund.status,
        "estimated_completion_at": (
            refund.estimated_completion_at.isoformat() if refund.estimated_completion_at else None
        ),
        "created_at": refund.created_at.isoformat() if refund.created_at else None,
        "updated_at": refund.updated_at.isoformat() if refund.updated_at else None,
        "is_demo_data": True,
    }


def serialize_order(order: Order) -> Dict[str, Any]:
    items = [
        {
            "id": item.id,
            "product_id": item.product_id,
            "product_name": item.product_name,
            "unit": item.unit,
            "quantity": item.quantity,
            "unit_price": round(float(item.unit_price), 2),
            "total_price": round(float(item.total_price), 2),
            "image_url": item.image_url,
        }
        for item in order.items
    ]
    delivery = None
    if order.delivery:
        delivery = {
            "partner_name": order.delivery.partner_name,
            "partner_phone": order.delivery.partner_phone,
            "vehicle_type": order.delivery.vehicle_type,
            "dark_store_name": order.delivery.dark_store_name,
            "eta_minutes": order.delivery.eta_minutes,
            "current_status_note": order.delivery.current_status_note,
            "delay_reason": order.delivery.delay_reason,
            "proof_of_delivery_note": order.delivery.proof_of_delivery_note,
            "updated_at": order.delivery.updated_at.isoformat() if order.delivery.updated_at else None,
        }
    payments = [
        {
            "payment_code": p.payment_code,
            "method": p.method,
            "amount": round(float(p.amount), 2),
            "status": p.status,
            "transaction_ref": p.transaction_ref,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
        }
        for p in order.payments
    ]
    refunds = [
        {
            "id": r.id,
            "refund_code": r.refund_code,
            "order_code": order.order_code,
            "payment_method": r.payment_method,
            "amount": round(float(r.amount), 2),
            "reason": r.reason,
            "status": r.status,
            "estimated_completion_at": (
                r.estimated_completion_at.isoformat() if r.estimated_completion_at else None
            ),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in order.refunds
    ]

    return {
        "id": order.id,
        "order_code": order.order_code,
        "status": order.status,
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "subtotal": round(float(order.subtotal), 2),
        "delivery_fee": round(float(order.delivery_fee), 2),
        "discount_amount": round(float(order.discount_amount), 2),
        "total_amount": round(float(order.total_amount), 2),
        "delivery_address": order.delivery_address,
        "placed_at": order.placed_at.isoformat() if order.placed_at else None,
        "estimated_delivery_at": (
            order.estimated_delivery_at.isoformat() if order.estimated_delivery_at else None
        ),
        "delivered_at": order.delivered_at.isoformat() if order.delivered_at else None,
        "cancelled_at": order.cancelled_at.isoformat() if order.cancelled_at else None,
        "cancellation_reason": order.cancellation_reason,
        "is_delayed": bool(order.is_delayed),
        "can_cancel": order.status in CANCELLABLE_STATUSES,
        "items": items,
        "item_count": sum(item.quantity for item in order.items),
        "delivery": delivery,
        "payments": payments,
        "refunds": refunds,
        "available_actions": get_available_support_actions(order.status, bool(order.is_delayed)),
        "is_demo_data": True,
    }


def get_customer_profile_for_user(
    commerce_db: Session,
    username: str,
) -> Optional[CustomerProfile]:
    return (
        commerce_db.query(CustomerProfile)
        .filter(CustomerProfile.auth_username == username)
        .first()
    )


def _require_customer_profile(commerce_db: Session, user: User) -> CustomerProfile:
    profile = get_customer_profile_for_user(commerce_db, user.username)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No commerce customer profile is linked to this account.",
        )
    return profile


def perform_order_cancellation(
    commerce_db: Session,
    order: Order,
    reason: str = "Customer requested cancellation via AssistIQ support",
) -> Dict[str, Any]:
    """Cancel an eligible order in commerce_demo.db and simulate refund if prepaid."""
    if order.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Order {order.order_code} cannot be cancelled because its current "
                f"status is '{order.status}'."
            ),
        )

    now = _utc_now()
    order.status = "Cancelled"
    order.cancelled_at = now
    order.cancellation_reason = reason.strip() or "Customer requested cancellation"

    if order.delivery:
        order.delivery.current_status_note = "Order cancelled before dispatch."
        order.delivery.eta_minutes = None
        order.delivery.updated_at = now

    refund_payload: Optional[Dict[str, Any]] = None
    is_cod = order.payment_method.lower() in {"cod", "cash on delivery", "cash"}
    if not is_cod and order.payment_status.lower() == "paid":
        order.payment_status = "Refund Initiated"
        refund = Refund(
            refund_code=f"BLK-REF-{uuid.uuid4().hex[:6].upper()}",
            order_id=order.id,
            customer_id=order.customer_id,
            payment_method=order.payment_method,
            amount=order.total_amount,
            reason=f"Cancellation refund for order {order.order_code}",
            status="Initiated",
            estimated_completion_at=now + timedelta(days=3),
            created_at=now,
            updated_at=now,
        )
        commerce_db.add(refund)
        commerce_db.flush()
        refund_payload = {
            "id": refund.id,
            "refund_code": refund.refund_code,
            "order_code": order.order_code,
            "payment_method": refund.payment_method,
            "amount": round(float(refund.amount), 2),
            "reason": refund.reason,
            "status": refund.status,
            "estimated_completion_at": refund.estimated_completion_at.isoformat(),
            "created_at": refund.created_at.isoformat(),
        }

    commerce_db.commit()
    commerce_db.refresh(order)

    return {
        "order": serialize_order(order),
        "refund": refund_payload,
        "is_demo_action": True,
        "message": (
            f"Demo cancellation confirmed for order {order.order_code}."
            + (
                f" A simulated refund ({refund_payload['refund_code']}) of "
                f"Rs. {refund_payload['amount']:.2f} has been initiated to {order.payment_method}."
                if refund_payload
                else " No refund is required for Cash on Delivery."
            )
        ),
    }


class CancelOrderRequest(BaseModel):
    confirmed: bool = Field(
        default=False,
        description="Must be explicitly true to cancel an order.",
    )
    reason: Optional[str] = Field(default=None, max_length=500)


@router.get("/me")
def get_my_profile(
    current_user: User = Depends(get_current_user),
    commerce_db: Session = Depends(get_commerce_db),
):
    """Return the authenticated user's linked commerce customer profile."""
    profile = _require_customer_profile(commerce_db, current_user)
    orders_count = commerce_db.query(Order).filter(Order.customer_id == profile.id).count()
    refunds_count = commerce_db.query(Refund).filter(Refund.customer_id == profile.id).count()
    return {
        "customer_code": profile.customer_code,
        "username": profile.auth_username,
        "full_name": profile.full_name,
        "first_name": profile.full_name.split()[0] if profile.full_name else profile.auth_username,
        "email": profile.email,
        "phone": profile.phone,
        "address_line": profile.address_line,
        "city": profile.city,
        "state": profile.state,
        "pincode": profile.pincode,
        "membership_tier": profile.membership_tier,
        "wallet_balance": round(float(profile.wallet_balance), 2),
        "orders_count": orders_count,
        "refunds_count": refunds_count,
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
        "is_demo_data": True,
    }


@router.get("/orders")
def list_my_orders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    commerce_db: Session = Depends(get_commerce_db),
):
    """List orders belonging exclusively to the authenticated customer."""
    profile = _require_customer_profile(commerce_db, current_user)
    query = (
        commerce_db.query(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.delivery),
            joinedload(Order.payments),
            joinedload(Order.refunds),
        )
        .filter(Order.customer_id == profile.id)
    )
    if status_filter:
        query = query.filter(Order.status == status_filter)
    orders = query.order_by(Order.placed_at.desc()).all()
    return {
        "orders": [serialize_order(o) for o in orders],
        "count": len(orders),
        "is_demo_data": True,
    }


@router.get("/orders/{order_code}")
def get_my_order(
    order_code: str,
    current_user: User = Depends(get_current_user),
    commerce_db: Session = Depends(get_commerce_db),
):
    """Retrieve a single order owned by the authenticated customer."""
    profile = _require_customer_profile(commerce_db, current_user)
    order = (
        commerce_db.query(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.delivery),
            joinedload(Order.payments),
            joinedload(Order.refunds),
        )
        .filter(Order.order_code == order_code.strip())
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.customer_id != profile.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this order.",
        )
    return serialize_order(order)


@router.post("/orders/{order_code}/cancel")
def cancel_my_order(
    order_code: str,
    payload: CancelOrderRequest,
    current_user: User = Depends(get_current_user),
    commerce_db: Session = Depends(get_commerce_db),
):
    """Cancel an eligible order after explicit confirmation (simulated demo operation)."""
    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit customer confirmation (confirmed=true) is required to cancel an order.",
        )
    profile = _require_customer_profile(commerce_db, current_user)
    order = (
        commerce_db.query(Order)
        .options(
            joinedload(Order.items),
            joinedload(Order.delivery),
            joinedload(Order.payments),
            joinedload(Order.refunds),
        )
        .filter(Order.order_code == order_code.strip())
        .first()
    )
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.customer_id != profile.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to cancel this order.",
        )
    return perform_order_cancellation(
        commerce_db=commerce_db,
        order=order,
        reason=payload.reason or "Customer requested cancellation",
    )


@router.get("/refunds")
def list_my_refunds(
    current_user: User = Depends(get_current_user),
    commerce_db: Session = Depends(get_commerce_db),
):
    """List refund records belonging exclusively to the authenticated customer."""
    profile = _require_customer_profile(commerce_db, current_user)
    refunds = (
        commerce_db.query(Refund)
        .options(joinedload(Refund.order))
        .filter(Refund.customer_id == profile.id)
        .order_by(Refund.created_at.desc())
        .all()
    )
    return {
        "refunds": [serialize_refund(r) for r in refunds],
        "count": len(refunds),
        "is_demo_data": True,
    }
