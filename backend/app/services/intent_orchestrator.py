"""Order-aware hybrid intent orchestrator for AssistIQ customer support chat.

Routes each customer turn to the right data source:
- Structured commerce data (commerce_demo.db): customer profile, orders, items,
  delivery partner info, payments, refunds, and confirmed demo cancellations.
- Transactional support actions (supportrag.db via TicketService): real support
  tickets and human-agent escalation with ownership checks.
- Advanced RAG policy retrieval (RAGPipeline + safe local Docs/policies BM25
  fallback when ChromaDB/Ollama is offline): refund, cancellation, delivery,
  warranty, payment, and escalation policies with source citations.

The orchestrator never invents order statuses, refund confirmations, or ticket
numbers. All simulated commerce mutations are clearly marked as demo actions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session, joinedload

from app.api.routes_commerce import (
    CANCELLABLE_STATUSES,
    get_customer_profile_for_user,
    perform_order_cancellation,
    serialize_order,
    serialize_refund,
)
from app.models import Conversation, User
from app.models.commerce import CustomerProfile, Order, Refund
from app.services.policy_sync import get_policies_dir, search_policies
from app.services.ticket_service import TicketService

# Regex for Blinkit-style demo order codes, e.g. BLK-ORD-1001
ORDER_CODE_PATTERN = re.compile(r"\b(BLK-ORD-\d+)\b", re.IGNORECASE)

# Locate backend/policies directory (single source of truth for auto-synced policy docs)
_POLICIES_DIR = get_policies_dir()


def search_local_policies(
    query: str,
    top_k: int = 3,
    db: Optional[Session] = None,
) -> List[Dict[str, Any]]:
    """Return top-k relevant policy sections from auto-synced DB chunks."""
    return search_policies(query=query, top_k=top_k, db=db)


@dataclass
class OrchestrationResult:
    answer: str
    intent: str
    citations: List[Dict[str, Any]] = field(default_factory=list)
    ticket_number: Optional[str] = None
    needs_escalation: bool = False
    reason_code: str = "none"
    order_code: Optional[str] = None
    order_summary: Optional[Dict[str, Any]] = None
    quick_replies: List[Dict[str, Any]] = field(default_factory=list)
    selectable_items: List[Dict[str, Any]] = field(default_factory=list)
    selectable_orders: List[Dict[str, Any]] = field(default_factory=list)
    refund_details: List[Dict[str, Any]] = field(default_factory=list)
    requires_confirmation: bool = False
    pending_action: Optional[Dict[str, Any]] = None
    is_demo_data: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "intent": self.intent,
            "citations": self.citations,
            "ticket_number": self.ticket_number,
            "needs_escalation": self.needs_escalation,
            "reason_code": self.reason_code,
            "order_code": self.order_code,
            "order_summary": self.order_summary,
            "quick_replies": self.quick_replies,
            "selectable_items": self.selectable_items,
            "selectable_orders": self.selectable_orders,
            "refund_details": self.refund_details,
            "requires_confirmation": self.requires_confirmation,
            "pending_action": self.pending_action,
            "is_demo_data": self.is_demo_data,
        }


def _summarize_order_compact(order_data: Dict[str, Any]) -> Dict[str, Any]:
    """Compact order snapshot safe to send alongside chat responses."""
    return {
        "order_code": order_data["order_code"],
        "status": order_data["status"],
        "placed_at": order_data["placed_at"],
        "total_amount": order_data["total_amount"],
        "payment_method": order_data["payment_method"],
        "payment_status": order_data["payment_status"],
        "item_count": order_data["item_count"],
        "is_delayed": order_data["is_delayed"],
        "can_cancel": order_data["can_cancel"],
        "delivery": order_data.get("delivery"),
        "available_actions": order_data.get("available_actions", []),
    }


def _selectable_items_from_order(order_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        {
            "product_id": item["product_id"],
            "product_name": item["product_name"],
            "unit": item["unit"],
            "quantity": item["quantity"],
            "unit_price": item["unit_price"],
            "image_url": item["image_url"],
        }
        for item in order_data.get("items", [])
    ]


def _selectable_orders_from_list(orders: List[Order]) -> List[Dict[str, Any]]:
    out = []
    for o in orders[:5]:
        out.append(
            {
                "order_code": o.order_code,
                "status": o.status,
                "total_amount": round(float(o.total_amount), 2),
                "placed_at": o.placed_at.isoformat() if o.placed_at else None,
                "item_count": sum(i.quantity for i in o.items),
                "label": f"{o.order_code} · {o.status} · Rs. {float(o.total_amount):.0f}",
            }
        )
    return out


def _quick_replies_for_order(order_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [
        {
            "id": a["id"],
            "label": a["label"],
            "message": a["label"],
            "action_id": a["id"],
        }
        for a in order_data.get("available_actions", [])
    ]


def _default_welcome_quick_replies(has_orders: bool) -> List[Dict[str, Any]]:
    replies = []
    if has_orders:
        replies.extend(
            [
                {
                    "id": "order_status",
                    "label": "Check my latest order",
                    "message": "What is the status of my latest order?",
                    "action_id": "order_status",
                },
                {
                    "id": "missing_item",
                    "label": "Report a missing item",
                    "message": "I received an incomplete order with a missing item.",
                    "action_id": "missing_item",
                },
                {
                    "id": "cancel_order",
                    "label": "Cancel an order",
                    "message": "I want to cancel my order.",
                    "action_id": "cancel_order",
                },
            ]
        )
    replies.extend(
        [
            {
                "id": "refund_status",
                "label": "Refund & payment status",
                "message": "Check my refund status.",
                "action_id": "refund_status",
            },
            {
                "id": "policy_question",
                "label": "Refund policy",
                "message": "What is your refund and return policy?",
                "action_id": "policy_question",
            },
            {
                "id": "talk_to_support",
                "label": "Talk to support agent",
                "message": "I want to talk to a human support agent.",
                "action_id": "talk_to_support",
            },
        ]
    )
    return replies


def build_welcome_message(
    first_name: str,
    order_data: Optional[Dict[str, Any]] = None,
    has_orders: bool = False,
) -> Dict[str, Any]:
    """Generate a Blinkit-style welcome payload optionally scoped to an order."""
    if order_data:
        msg = (
            f"Hi {first_name}! Welcome to AssistIQ customer support.\n\n"
            f"I've pulled up order **{order_data['order_code']}** "
            f"(currently **{order_data['status']}**, Rs. {order_data['total_amount']:.2f}). "
            "How can I help you with this order?"
        )
        return {
            "answer": msg,
            "intent": "greeting",
            "order_code": order_data["order_code"],
            "order_summary": _summarize_order_compact(order_data),
            "quick_replies": _quick_replies_for_order(order_data),
            "selectable_items": _selectable_items_from_order(order_data),
            "is_demo_data": True,
        }

    msg = f"Hi {first_name}! Welcome to customer support.\n\nHow can we help you today?"
    return {
        "answer": msg,
        "intent": "greeting",
        "order_code": None,
        "order_summary": None,
        "quick_replies": _default_welcome_quick_replies(has_orders=has_orders),
        "selectable_items": [],
        "is_demo_data": True,
    }


def classify_intent(
    message: str,
    action_id: Optional[str] = None,
    has_selected_items: bool = False,
) -> str:
    """Classify customer intent using explicit action IDs first, then hybrid rules."""
    if action_id:
        action_map = {
            "missing_item": "missing_item",
            "report_missing_item": "missing_item",
            "wrong_item": "wrong_item",
            "report_wrong_item": "wrong_item",
            "cancel_order": "cancel_order",
            "confirm_cancel_order": "cancel_order",
            "abort_cancel_order": "order_status",
            "order_delayed": "delivery_issue",
            "order_not_arrived": "delivery_issue",
            "delivery_issue": "delivery_issue",
            "refund_status": "refund_status",
            "payment_issue": "refund_status",
            "request_refund_ticket": "create_issue_ticket",
            "product_quality": "product_quality",
            "talk_to_support": "human_escalation",
            "escalate_human": "human_escalation",
            "order_status": "order_status",
            "select_order": "order_status",
            "policy_question": "policy_question",
        }
        if action_id in action_map:
            return action_map[action_id]

    lower = message.lower().strip()

    # Pure greetings
    if re.match(r"^(hi|hello|hey|good morning|good afternoon|good evening|namaste)[!. ]*$", lower):
        return "greeting"

    # Explicit human escalation requests
    if any(
        kw in lower
        for kw in (
            "human",
            "live agent",
            "real person",
            "talk to support",
            "talk to agent",
            "speak to agent",
            "customer care",
            "escalate",
            "representative",
            "connect me to",
            "create a ticket",
            "raise a ticket",
        )
    ):
        return "human_escalation"

    # Policy / FAQ questions (should go to RAG before transactional guesses)
    is_policy_phrasing = any(
        kw in lower
        for kw in (
            "policy",
            "rules",
            "terms",
            "how long does",
            "how many days",
            "eligible for",
            "eligibility",
            "warranty",
            "privacy",
            "account deletion",
            "data protection",
            "terms and conditions",
            "guidelines",
        )
    )
    if is_policy_phrasing:
        return "policy_question"

    # Order cancellation
    if any(
        kw in lower
        for kw in ("cancel my order", "cancel order", "cancel this", "want to cancel", "cancellation", "cancel ")
    ) or lower == "cancel":
        return "cancel_order"

    # Missing items
    if any(
        kw in lower
        for kw in ("missing item", "missing product", "missing", "incomplete order", "not in the bag", "left out", "didn't receive one", "item is missing")
    ):
        return "missing_item"

    # Wrong item delivered
    if any(
        kw in lower
        for kw in ("wrong item", "wrong product", "incorrect item", "different item", "sent the wrong", "received wrong")
    ):
        return "wrong_item"

    # Product quality / damaged / expired
    if any(
        kw in lower
        for kw in ("expired", "damaged", "spoiled", "rotten", "broken", "poor quality", "bad quality", "quality issue", "leaking", "incorrect quantity")
    ):
        return "product_quality"

    # Refund & payment
    if any(
        kw in lower
        for kw in ("refund", "money back", "payment deducted", "duplicate payment", "charged twice", "payment failed", "payment failure", "payment issue")
    ):
        return "refund_status"

    # Delivery issues
    if any(
        kw in lower
        for kw in ("delayed", "delay", "late", "where is my order", "has not arrived", "not arrived", "not delivered", "marked delivered", "delivery partner", "delivery issue", "eta", "tracking", "track my order")
    ):
        return "delivery_issue"

    # Order lookup / status
    if ORDER_CODE_PATTERN.search(message) or any(
        kw in lower
        for kw in ("latest order", "last order", "recent order", "my order", "order status", "order details", "show my orders", "placed today")
    ):
        return "order_status"

    # If customer picked items without explicit action, treat as issue follow-up
    if has_selected_items:
        return "missing_item"

    return "policy_question"


class HybridIntentOrchestrator:
    """Orchestrates order-aware conversations using structured DBs + RAG."""

    def __init__(
        self,
        db: Session,
        commerce_db: Session,
        rag_runner: Optional[Callable[[str, List[Dict[str, str]], int], Dict[str, Any]]] = None,
    ):
        self.db = db
        self.commerce_db = commerce_db
        self.rag_runner = rag_runner
        self.ticket_service = TicketService(db)

    def _get_customer_orders(self, profile: CustomerProfile) -> List[Order]:
        return (
            self.commerce_db.query(Order)
            .options(
                joinedload(Order.items),
                joinedload(Order.delivery),
                joinedload(Order.payments),
                joinedload(Order.refunds),
            )
            .filter(Order.customer_id == profile.id)
            .order_by(Order.placed_at.desc())
            .all()
        )

    def _get_order_by_code_for_profile(
        self,
        profile: CustomerProfile,
        order_code: str,
    ) -> Tuple[Optional[Order], bool]:
        """Return (order, forbidden_other_owner)."""
        order = (
            self.commerce_db.query(Order)
            .options(
                joinedload(Order.items),
                joinedload(Order.delivery),
                joinedload(Order.payments),
                joinedload(Order.refunds),
            )
            .filter(Order.order_code == order_code.strip().upper())
            .first()
        )
        if not order:
            return None, False
        if order.customer_id != profile.id:
            return None, True
        return order, False

    def _match_mentioned_items(self, message: str, order_data: Dict[str, Any]) -> List[str]:
        """Match product names mentioned in natural language against the order's items."""
        lower = message.lower()
        matched: List[str] = []
        for item in order_data.get("items", []):
            name = item["product_name"]
            if name.lower() in lower:
                matched.append(name)
                continue
            # Match distinctive words (>= 4 chars) such as "milk", "bread", "paneer", "eggs"
            words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) >= 4]
            if any(re.search(rf"\b{re.escape(w)}\b", lower) for w in words):
                matched.append(name)
        return matched

    def _infer_active_issue_from_history(self, history: List[Dict[str, str]]) -> Optional[str]:
        """Infer whether the previous turn was collecting info for a specific issue."""
        for turn in reversed(history[-6:]):
            if turn.get("role") != "assistant":
                continue
            txt = (turn.get("content") or "").lower()
            if "missing item" in txt or "which item is missing" in txt or "missing from your order" in txt:
                return "missing_item"
            if "wrong item" in txt or "received incorrectly" in txt or "received wrong" in txt:
                return "wrong_item"
            if "expired" in txt or "damaged" in txt or "quality issue" in txt or "affected item" in txt:
                return "product_quality"
            if "cancel" in txt and "confirm" in txt:
                return "cancel_order"
        return None

    def _run_policy_rag(
        self,
        question: str,
        history: List[Dict[str, str]],
        conversation_id: int,
    ) -> Tuple[str, List[Dict[str, Any]], bool, str]:
        """Run existing RAGPipeline if available, otherwise fall back to local Docs/policies BM25."""
        if self.rag_runner is not None:
            try:
                rag_result = self.rag_runner(question, history, conversation_id)
                reason_code = rag_result.get("reason_code", "none")
                citations = rag_result.get("citations", []) or []
                answer = rag_result.get("answer", "")
                if citations and reason_code not in ("llm_error", "low_evidence"):
                    return (
                        answer,
                        citations,
                        bool(rag_result.get("needs_escalation", False)),
                        reason_code,
                    )
            except Exception:
                pass

        # Safe fallback: auto-synced DB-backed BM25 over backend/policies/*.md
        local_hits = search_policies(question, top_k=3, db=self.db)
        if not local_hits:
            return (
                "I couldn't find a reliable answer in our current policy documents. "
                "Would you like me to connect you with a human support agent?",
                [],
                True,
                "low_evidence",
            )

        top = local_hits[0]
        summary_lines = [
            f"Based on **{top['document_title']}** ({top['section']}):",
            "",
            top["excerpt"],
        ]
        if len(local_hits) > 1:
            summary_lines.extend(
                [
                    "",
                    f"Related guidance can also be found in **{local_hits[1]['document_title']}** ({local_hits[1]['section']}).",
                ]
            )
        summary_lines.extend(
            [
                "",
                "Please let me know if you'd like help with a specific order or prefer to talk to a support agent.",
            ]
        )
        citations = [
            {
                "document_id": hit["document_id"],
                "document_title": hit["document_title"],
                "section": hit["section"],
                "page": hit["page"],
                "chunk_id": hit["chunk_id"],
                "excerpt": hit["excerpt"],
            }
            for hit in local_hits
        ]
        return "\n".join(summary_lines), citations, False, "none"

    def _create_support_ticket(
        self,
        *,
        user: User,
        conversation: Conversation,
        order_code: Optional[str],
        category: str,
        priority: str,
        subject: str,
        description: str,
    ) -> Dict[str, Any]:
        return self.ticket_service.create_ticket(
            conversation_id=conversation.id,
            customer_id=user.id,
            category=category,
            priority=priority,
            subject=subject,
            escalation_reason=description,
            actor_role=user.role,
            order_code=order_code,
        )

    def handle_message(
        self,
        *,
        user: User,
        conversation: Conversation,
        message: str,
        history: List[Dict[str, str]],
        explicit_order_code: Optional[str] = None,
        action_id: Optional[str] = None,
        selected_items: Optional[List[str]] = None,
        confirmed: Optional[bool] = None,
        issue_description: Optional[str] = None,
    ) -> OrchestrationResult:
        """Process one customer message and return a structured, grounded response."""
        profile = get_customer_profile_for_user(self.commerce_db, user.username)
        customer_orders = self._get_customer_orders(profile) if profile else []
        first_name = (
            profile.full_name.split()[0]
            if profile and profile.full_name
            else user.username
        )

        # ------------------------------------------------------------------
        # 1. Resolve order context (explicit > message code > conversation > relative)
        # ------------------------------------------------------------------
        mentioned_code_match = ORDER_CODE_PATTERN.search(message)
        requested_code = (
            explicit_order_code.strip().upper()
            if explicit_order_code
            else (mentioned_code_match.group(1).upper() if mentioned_code_match else None)
        )

        order: Optional[Order] = None
        if requested_code and profile:
            order, forbidden = self._get_order_by_code_for_profile(profile, requested_code)
            if forbidden:
                return OrchestrationResult(
                    answer=(
                        f"I can't access order **{requested_code}** because it isn't associated with your account. "
                        "Please select one of your own orders below."
                    ),
                    intent="order_access_denied",
                    needs_escalation=False,
                    reason_code="none",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            if not order:
                return OrchestrationResult(
                    answer=(
                        f"I couldn't find an order with code **{requested_code}** on your account. "
                        "Please choose one of your orders below so I can help."
                    ),
                    intent="order_not_found",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            if conversation.order_code != order.order_code:
                conversation.order_code = order.order_code
                self.db.commit()
        elif profile and conversation.order_code:
            order, _ = self._get_order_by_code_for_profile(profile, conversation.order_code)

        lower = message.lower().strip()
        if not order and profile and customer_orders:
            if any(
                kw in lower
                for kw in ("latest order", "last order", "recent order", "order placed today", "today's order")
            ) or action_id == "order_status":
                order = customer_orders[0]
                conversation.order_code = order.order_code
                self.db.commit()

        order_data = serialize_order(order) if order else None

        # ------------------------------------------------------------------
        # 2. Classify intent (with multi-turn follow-up resolution)
        # ------------------------------------------------------------------
        inferred_items = list(selected_items or [])
        if not inferred_items and order_data:
            inferred_items = self._match_mentioned_items(message, order_data)

        intent = classify_intent(
            message=message,
            action_id=action_id,
            has_selected_items=bool(inferred_items),
        )

        # Follow-up continuity: if the customer simply replies with an item name or "yes"
        if intent in ("policy_question", "missing_item") and not action_id:
            prev_issue = self._infer_active_issue_from_history(history)
            if prev_issue == "wrong_item" and inferred_items:
                intent = "wrong_item"
            elif prev_issue == "product_quality" and inferred_items:
                intent = "product_quality"
            elif prev_issue == "missing_item" and inferred_items:
                intent = "missing_item"
            elif prev_issue == "cancel_order" and lower in ("yes", "yes cancel", "confirm", "confirm cancellation", "go ahead"):
                intent = "cancel_order"
                confirmed = True

        # ------------------------------------------------------------------
        # 3. Route by intent
        # ------------------------------------------------------------------

        # 3a. Greeting
        if intent == "greeting":
            welcome = build_welcome_message(
                first_name=first_name,
                order_data=order_data,
                has_orders=bool(customer_orders),
            )
            return OrchestrationResult(
                answer=welcome["answer"],
                intent="greeting",
                order_code=welcome["order_code"],
                order_summary=welcome["order_summary"],
                quick_replies=welcome["quick_replies"],
                selectable_items=welcome["selectable_items"],
            )

        # 3b. Explicit human escalation
        if intent == "human_escalation":
            ticket = self._create_support_ticket(
                user=user,
                conversation=conversation,
                order_code=order_data["order_code"] if order_data else None,
                category="escalation",
                priority="high",
                subject=(
                    f"Customer requested human agent ({order_data['order_code']})"
                    if order_data
                    else "Customer requested human support agent"
                ),
                description=issue_description or message,
            )
            return OrchestrationResult(
                answer=(
                    f"I've escalated this to our support team and created ticket **{ticket['ticket_number']}**"
                    + (f" linked to order **{order_data['order_code']}**" if order_data else "")
                    + ". A human support agent will review your conversation shortly."
                ),
                intent="human_escalation",
                ticket_number=ticket["ticket_number"],
                needs_escalation=True,
                reason_code="explicit_human_request",
                order_code=order_data["order_code"] if order_data else None,
                order_summary=_summarize_order_compact(order_data) if order_data else None,
                quick_replies=[
                    {
                        "id": "order_status",
                        "label": "Back to order details",
                        "message": f"Show details for {order_data['order_code']}",
                        "action_id": "order_status",
                    }
                ]
                if order_data
                else _default_welcome_quick_replies(bool(customer_orders)),
            )

        # 3c. Ticket creation follow-up for missing/wrong/quality item
        if intent == "create_issue_ticket":
            if not order_data:
                return OrchestrationResult(
                    answer="Please select an order first so I can submit your refund or support ticket.",
                    intent="create_issue_ticket",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            prev_issue = self._infer_active_issue_from_history(history) or "missing_item"
            items_text = ", ".join(inferred_items) if inferred_items else "Order item(s)"
            category_map = {
                "missing_item": "missing_item",
                "wrong_item": "wrong_item",
                "product_quality": "product_quality",
            }
            cat = category_map.get(prev_issue, "returns")
            ticket = self._create_support_ticket(
                user=user,
                conversation=conversation,
                order_code=order_data["order_code"],
                category=cat,
                priority="high" if cat == "missing_item" else "normal",
                subject=f"{cat.replace('_', ' ').title()}: {items_text} ({order_data['order_code']})",
                description=(
                    issue_description
                    or f"Customer reported {cat.replace('_', ' ')} for {items_text} in order {order_data['order_code']}. Message: {message}"
                ),
            )
            return OrchestrationResult(
                answer=(
                    f"Done! I've created support ticket **{ticket['ticket_number']}** for **{items_text}** "
                    f"in order **{order_data['order_code']}**.\n\n"
                    "Our team will review this and update your ticket (demo support workflow — no real refund has been charged or credited)."
                ),
                intent=cat,
                ticket_number=ticket["ticket_number"],
                needs_escalation=True,
                reason_code=cat,
                order_code=order_data["order_code"],
                order_summary=_summarize_order_compact(order_data),
                quick_replies=[
                    {
                        "id": "report_another",
                        "label": "Report another item",
                        "message": "I want to report another missing item.",
                        "action_id": "missing_item",
                    },
                    {
                        "id": "talk_to_support",
                        "label": "Talk to support",
                        "message": "I want to talk to a human support agent.",
                        "action_id": "talk_to_support",
                    },
                ],
            )

        # 3d. Refund & payment status
        if intent == "refund_status":
            if not profile:
                answer, citations, esc, reason = self._run_policy_rag(message, history, conversation.id)
                return OrchestrationResult(
                    answer=answer,
                    intent="refund_status",
                    citations=citations,
                    needs_escalation=esc,
                    reason_code=reason,
                )
            refund_query = (
                self.commerce_db.query(Refund)
                .options(joinedload(Refund.order))
                .filter(Refund.customer_id == profile.id)
            )
            if order:
                refund_query = refund_query.filter(Refund.order_id == order.id)
            refunds = [serialize_refund(r) for r in refund_query.order_by(Refund.created_at.desc()).all()]

            if refunds:
                lines = [
                    "Here are the demo refund details"
                    + (f" for order **{order_data['order_code']}**" if order_data else " on your account")
                    + ":"
                ]
                for ref in refunds[:5]:
                    est = ref["estimated_completion_at"][:10] if ref.get("estimated_completion_at") else "within 3–5 business days"
                    lines.append(
                        f"- **{ref['refund_code']}** (Order {ref['order_code']}): "
                        f"Rs. {ref['amount']:.2f} via {ref['payment_method']} — **{ref['status']}** "
                        f"(Est. {est})"
                    )
                answer = "\n".join(lines)
                return OrchestrationResult(
                    answer=answer,
                    intent="refund_status",
                    order_code=order_data["order_code"] if order_data else None,
                    order_summary=_summarize_order_compact(order_data) if order_data else None,
                    refund_details=refunds,
                    quick_replies=[
                        {
                            "id": "policy_question",
                            "label": "Refund policy timeline",
                            "message": "How long does a refund take according to your policy?",
                            "action_id": "policy_question",
                        },
                        {
                            "id": "talk_to_support",
                            "label": "Refund not received",
                            "message": "My refund has not been received yet, please connect me to support.",
                            "action_id": "talk_to_support",
                        },
                    ],
                )

            policy_answer, citations, _, _ = self._run_policy_rag(
                "refund processing timeline payment deducted failed duplicate",
                history,
                conversation.id,
            )
            prefix = (
                f"I don't see any refund record yet for order **{order_data['order_code']}**."
                if order_data
                else "I don't see any refund records on your account right now."
            )
            return OrchestrationResult(
                answer=f"{prefix}\n\n{policy_answer}",
                intent="refund_status",
                citations=citations,
                order_code=order_data["order_code"] if order_data else None,
                order_summary=_summarize_order_compact(order_data) if order_data else None,
                selectable_orders=_selectable_orders_from_list(customer_orders) if not order_data else [],
                quick_replies=[
                    {
                        "id": "talk_to_support",
                        "label": "Report payment issue",
                        "message": "I have a payment issue and need a human agent.",
                        "action_id": "talk_to_support",
                    }
                ],
            )

        # 3e. Order lookup / status
        if intent == "order_status":
            if action_id == "abort_cancel_order" and order_data:
                return OrchestrationResult(
                    answer=f"No problem! Order **{order_data['order_code']}** has not been cancelled. How else can I help you with it?",
                    intent="order_status",
                    order_code=order_data["order_code"],
                    order_summary=_summarize_order_compact(order_data),
                    quick_replies=_quick_replies_for_order(order_data),
                )
            if not order_data:
                if not customer_orders:
                    return OrchestrationResult(
                        answer="I couldn't find any orders linked to your account yet.",
                        intent="order_status",
                        quick_replies=_default_welcome_quick_replies(False),
                    )
                return OrchestrationResult(
                    answer="Which order would you like help with? Please select one below:",
                    intent="order_status",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            delivery = order_data.get("delivery")
            lines = [
                f"Here's the current status of order **{order_data['order_code']}**:",
                f"- Status: **{order_data['status']}**",
                f"- Total: **Rs. {order_data['total_amount']:.2f}** ({order_data['payment_method']} — {order_data['payment_status']})",
                f"- Items: **{order_data['item_count']}** item(s)",
            ]
            if delivery:
                if delivery.get("eta_minutes"):
                    lines.append(f"- ETA: **~{delivery['eta_minutes']} mins** ({delivery.get('dark_store_name', '')})")
                if delivery.get("current_status_note"):
                    lines.append(f"- Update: {delivery['current_status_note']}")
                if order_data.get("is_delayed") and delivery.get("delay_reason"):
                    lines.append(f"- Delay reason: {delivery['delay_reason']}")
            return OrchestrationResult(
                answer="\n".join(lines),
                intent="order_status",
                order_code=order_data["order_code"],
                order_summary=_summarize_order_compact(order_data),
                quick_replies=_quick_replies_for_order(order_data),
                selectable_items=_selectable_items_from_order(order_data),
            )

        # 3f. Order cancellation (NEVER cancel without explicit confirmed=True)
        if intent == "cancel_order":
            if not order_data or not order:
                return OrchestrationResult(
                    answer="I can check whether your order is eligible for cancellation. Please select the order below:",
                    intent="cancel_order",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            if order.status not in CANCELLABLE_STATUSES:
                reason_text = (
                    f"Order **{order_data['order_code']}** cannot be cancelled because its current status is **{order_data['status']}**."
                )
                if order.status == "Delivered":
                    reason_text += " If there's a problem with an item, I can help you report a missing, wrong, or damaged product instead."
                elif order.status == "Out for Delivery":
                    reason_text += " Once out for delivery, orders can no longer be cancelled directly. I can connect you with support or help with a delivery issue."
                return OrchestrationResult(
                    answer=reason_text,
                    intent="cancel_order",
                    order_code=order_data["order_code"],
                    order_summary=_summarize_order_compact(order_data),
                    quick_replies=_quick_replies_for_order(order_data),
                )
            if confirmed is True or action_id == "confirm_cancel_order":
                result = perform_order_cancellation(
                    commerce_db=self.commerce_db,
                    order=order,
                    reason=issue_description or "Customer confirmed cancellation via AssistIQ chat",
                )
                updated_order = result["order"]
                refund_obj = result.get("refund")
                return OrchestrationResult(
                    answer=result["message"],
                    intent="cancel_order",
                    order_code=updated_order["order_code"],
                    order_summary=_summarize_order_compact(updated_order),
                    refund_details=[refund_obj] if refund_obj else [],
                    quick_replies=_quick_replies_for_order(updated_order),
                )
            # Ask for explicit confirmation before mutating commerce_demo.db
            is_cod = order.payment_method.lower() in {"cod", "cash on delivery", "cash"}
            refund_note = (
                "No refund will be needed since this is a Cash on Delivery order."
                if is_cod
                else f"A simulated refund of **Rs. {order_data['total_amount']:.2f}** will be initiated to **{order_data['payment_method']}**."
            )
            return OrchestrationResult(
                answer=(
                    f"Your order **{order_data['order_code']}** (status: **{order_data['status']}**) is eligible for cancellation.\n\n"
                    f"{refund_note}\n\n"
                    "Please confirm if you would like to proceed with cancelling this demo order."
                ),
                intent="cancel_order",
                order_code=order_data["order_code"],
                order_summary=_summarize_order_compact(order_data),
                requires_confirmation=True,
                pending_action={
                    "type": "cancel_order",
                    "order_code": order_data["order_code"],
                },
                quick_replies=[
                    {
                        "id": "confirm_cancel_order",
                        "label": f"Yes, cancel {order_data['order_code']}",
                        "message": f"Yes, confirm cancellation for {order_data['order_code']}.",
                        "action_id": "confirm_cancel_order",
                    },
                    {
                        "id": "abort_cancel_order",
                        "label": "No, keep my order",
                        "message": f"No, please keep my order {order_data['order_code']}.",
                        "action_id": "abort_cancel_order",
                    },
                ],
            )

        # 3g. Missing items workflow
        if intent == "missing_item":
            if not order_data:
                return OrchestrationResult(
                    answer="Sorry about that! Please select the order that has a missing item:",
                    intent="missing_item",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            if not inferred_items:
                return OrchestrationResult(
                    answer=(
                        f"Sorry about that! Let's resolve the missing item in order **{order_data['order_code']}**.\n\n"
                        "Please select the missing item from your order below:"
                    ),
                    intent="missing_item",
                    order_code=order_data["order_code"],
                    order_summary=_summarize_order_compact(order_data),
                    selectable_items=_selectable_items_from_order(order_data),
                )
            items_label = ", ".join(inferred_items)
            return OrchestrationResult(
                answer=(
                    f"Thanks for letting us know that **{items_label}** is missing from order **{order_data['order_code']}**.\n\n"
                    "What would you like us to help you with?"
                ),
                intent="missing_item",
                order_code=order_data["order_code"],
                order_summary=_summarize_order_compact(order_data),
                selectable_items=_selectable_items_from_order(order_data),
                quick_replies=[
                    {
                        "id": "request_refund_ticket",
                        "label": "Request a refund ticket",
                        "message": f"Please raise a refund ticket for missing {items_label}.",
                        "action_id": "request_refund_ticket",
                    },
                    {
                        "id": "missing_item",
                        "label": "Report another missing item",
                        "message": "I also have another missing item.",
                        "action_id": "missing_item",
                    },
                    {
                        "id": "talk_to_support",
                        "label": "Talk to support",
                        "message": f"I want to talk to support about missing {items_label}.",
                        "action_id": "talk_to_support",
                    },
                ],
            )

        # 3h. Wrong item workflow
        if intent == "wrong_item":
            if not order_data:
                return OrchestrationResult(
                    answer="Sorry for the inconvenience! Please select the order where you received the wrong item:",
                    intent="wrong_item",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            if not inferred_items:
                return OrchestrationResult(
                    answer=(
                        f"Sorry for the inconvenience with order **{order_data['order_code']}**.\n\n"
                        "Please select the item you expected or received incorrectly:"
                    ),
                    intent="wrong_item",
                    order_code=order_data["order_code"],
                    order_summary=_summarize_order_compact(order_data),
                    selectable_items=_selectable_items_from_order(order_data),
                )
            items_label = ", ".join(inferred_items)
            return OrchestrationResult(
                answer=(
                    f"Got it — you reported a wrong item issue involving **{items_label}** in order **{order_data['order_code']}**.\n\n"
                    "Would you like me to create a support ticket so our team can arrange a resolution?"
                ),
                intent="wrong_item",
                order_code=order_data["order_code"],
                order_summary=_summarize_order_compact(order_data),
                selectable_items=_selectable_items_from_order(order_data),
                quick_replies=[
                    {
                        "id": "request_refund_ticket",
                        "label": "Create wrong-item ticket",
                        "message": f"Please create a wrong-item ticket for {items_label}.",
                        "action_id": "request_refund_ticket",
                    },
                    {
                        "id": "talk_to_support",
                        "label": "Talk to support",
                        "message": "I want to talk to a human support agent.",
                        "action_id": "talk_to_support",
                    },
                ],
            )

        # 3i. Product quality workflow
        if intent == "product_quality":
            if not order_data:
                return OrchestrationResult(
                    answer="I'm sorry you received a damaged or poor-quality item. Please select the affected order:",
                    intent="product_quality",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            if not inferred_items:
                return OrchestrationResult(
                    answer=(
                        f"Sorry about the quality issue in order **{order_data['order_code']}**.\n\n"
                        "Please select the affected item below:"
                    ),
                    intent="product_quality",
                    order_code=order_data["order_code"],
                    order_summary=_summarize_order_compact(order_data),
                    selectable_items=_selectable_items_from_order(order_data),
                )
            items_label = ", ".join(inferred_items)
            return OrchestrationResult(
                answer=(
                    f"Thanks for reporting the quality issue with **{items_label}** from order **{order_data['order_code']}**.\n\n"
                    "Would you like me to raise a support ticket for review?"
                ),
                intent="product_quality",
                order_code=order_data["order_code"],
                order_summary=_summarize_order_compact(order_data),
                selectable_items=_selectable_items_from_order(order_data),
                quick_replies=[
                    {
                        "id": "request_refund_ticket",
                        "label": "Raise quality complaint ticket",
                        "message": f"Please create a product quality ticket for {items_label}.",
                        "action_id": "request_refund_ticket",
                    },
                    {
                        "id": "talk_to_support",
                        "label": "Talk to support",
                        "message": "I want to talk to a human support agent.",
                        "action_id": "talk_to_support",
                    },
                ],
            )

        # 3j. Delivery issues workflow
        if intent == "delivery_issue":
            if not order_data:
                return OrchestrationResult(
                    answer="I can check your delivery update right away. Please select the order below:",
                    intent="delivery_issue",
                    selectable_orders=_selectable_orders_from_list(customer_orders),
                )
            delivery = order_data.get("delivery")
            lines = [f"Here is the simulated delivery status for order **{order_data['order_code']}** ({order_data['status']}):"]
            if delivery:
                lines.append(f"- Delivery partner: **{delivery.get('partner_name', 'Assigned soon')}** ({delivery.get('partner_phone', 'N/A')})")
                lines.append(f"- Dark store: {delivery.get('dark_store_name', 'N/A')}")
                if delivery.get("eta_minutes"):
                    lines.append(f"- Estimated arrival: **~{delivery['eta_minutes']} mins**")
                if delivery.get("current_status_note"):
                    lines.append(f"- Status note: {delivery['current_status_note']}")
                if delivery.get("delay_reason"):
                    lines.append(f"- Delay reason: **{delivery['delay_reason']}**")
                if delivery.get("proof_of_delivery_note"):
                    lines.append(f"- Delivery note: {delivery['proof_of_delivery_note']}")
            else:
                lines.append("No delivery partner update is recorded yet for this order.")
            return OrchestrationResult(
                answer="\n".join(lines),
                intent="delivery_issue",
                order_code=order_data["order_code"],
                order_summary=_summarize_order_compact(order_data),
                quick_replies=[
                    {
                        "id": "talk_to_support",
                        "label": "Escalate delivery issue",
                        "message": f"I need a human agent to investigate delivery for {order_data['order_code']}.",
                        "action_id": "talk_to_support",
                    },
                    *(
                        [
                            {
                                "id": "cancel_order",
                                "label": "Cancel order",
                                "message": f"I want to cancel order {order_data['order_code']}.",
                                "action_id": "cancel_order",
                            }
                        ]
                        if order_data["can_cancel"]
                        else []
                    ),
                ],
            )

        # 3k. Default: Policy / Knowledge question via RAG (+ local BM25 fallback)
        answer, citations, needs_esc, reason_code = self._run_policy_rag(
            question=message,
            history=history,
            conversation_id=conversation.id,
        )
        return OrchestrationResult(
            answer=answer,
            intent="policy_question",
            citations=citations,
            needs_escalation=needs_esc,
            reason_code=reason_code,
            order_code=order_data["order_code"] if order_data else None,
            order_summary=_summarize_order_compact(order_data) if order_data else None,
            quick_replies=[
                {
                    "id": "talk_to_support",
                    "label": "Talk to support agent",
                    "message": "I want to talk to a human support agent.",
                    "action_id": "talk_to_support",
                }
            ]
            if needs_esc
            else [],
        )
