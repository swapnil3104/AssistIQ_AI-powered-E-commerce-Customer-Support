"""Unit and integration tests for Phase 2: Order-Aware Chat & Hybrid Intent Orchestration."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.commerce_db import CommerceBase
from app.core.db import Base
from app.models import Conversation, Ticket, User
from app.models.commerce import (
    CustomerProfile,
    DeliveryInfo,
    Order,
    OrderItem,
    Product,
    Refund,
)
from app.services.intent_orchestrator import (
    HybridIntentOrchestrator,
    build_welcome_message,
    classify_intent,
    search_local_policies,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture()
def test_dbs():
    """Create isolated in-memory SQLite sessions for auth/support and commerce demo DBs."""
    app_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    commerce_engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})

    Base.metadata.create_all(bind=app_engine)
    CommerceBase.metadata.create_all(bind=commerce_engine)

    AppSession = sessionmaker(bind=app_engine)
    CommerceSession = sessionmaker(bind=commerce_engine)

    app_db = AppSession()
    commerce_db = CommerceSession()

    # Seed two users
    rahul = User(
        username="rahul.sharma",
        email="rahul.sharma@example.com",
        password_hash="hashed",
        role="customer",
    )
    priya = User(
        username="priya.patel",
        email="priya.patel@example.com",
        password_hash="hashed",
        role="customer",
    )
    app_db.add_all([rahul, priya])
    app_db.commit()
    app_db.refresh(rahul)
    app_db.refresh(priya)

    # Seed commerce profiles
    rahul_profile = CustomerProfile(
        customer_code="BLK-CUST-10245",
        auth_username="rahul.sharma",
        full_name="Rahul Sharma",
        email="rahul.sharma@example.com",
        phone="+91 98765 43210",
        address_line="Flat 402, Baner",
        city="Pune",
        state="Maharashtra",
        pincode="411045",
    )
    priya_profile = CustomerProfile(
        customer_code="BLK-CUST-10246",
        auth_username="priya.patel",
        full_name="Priya Patel",
        email="priya.patel@example.com",
        phone="+91 98234 56781",
        address_line="Satellite",
        city="Ahmedabad",
        state="Gujarat",
        pincode="380015",
    )
    commerce_db.add_all([rahul_profile, priya_profile])
    commerce_db.flush()

    milk = Product(
        sku="SKU-MILK-1L",
        name="Amul Taaza Toned Milk",
        brand="Amul",
        category="Dairy",
        unit="1 L",
        price=60.0,
        mrp=62.0,
        image_url="https://example.com/milk.png",
        is_perishable=True,
        expiry_days=3,
    )
    bread = Product(
        sku="SKU-BREAD-400G",
        name="Harvest Gold Brown Bread",
        brand="Harvest Gold",
        category="Bakery",
        unit="400 g",
        price=45.0,
        mrp=50.0,
        image_url="https://example.com/bread.png",
        is_perishable=True,
        expiry_days=4,
    )
    commerce_db.add_all([milk, bread])
    commerce_db.flush()

    now = _utc_now()

    # Order 1: Rahul's Delivered order
    delivered_order = Order(
        order_code="BLK-ORD-1001",
        customer_id=rahul_profile.id,
        status="Delivered",
        payment_method="UPI",
        payment_status="Paid",
        subtotal=105.0,
        delivery_fee=0.0,
        discount_amount=0.0,
        total_amount=105.0,
        delivery_address="Flat 402, Baner, Pune",
        placed_at=now - timedelta(days=1),
        delivered_at=now - timedelta(days=1) + timedelta(minutes=12),
    )
    commerce_db.add(delivered_order)
    commerce_db.flush()
    commerce_db.add_all([
        OrderItem(
            order_id=delivered_order.id,
            product_id=milk.id,
            product_name=milk.name,
            unit=milk.unit,
            quantity=1,
            unit_price=60.0,
            total_price=60.0,
            image_url=milk.image_url,
        ),
        OrderItem(
            order_id=delivered_order.id,
            product_id=bread.id,
            product_name=bread.name,
            unit=bread.unit,
            quantity=1,
            unit_price=45.0,
            total_price=45.0,
            image_url=bread.image_url,
        ),
        DeliveryInfo(
            order_id=delivered_order.id,
            partner_name="Rohan Deshmukh",
            partner_phone="+91 90000 11111",
            dark_store_name="Baner Dark Store #4",
            eta_minutes=None,
            current_status_note="Delivered at door.",
            proof_of_delivery_note="Left with security guard.",
        ),
    ])

    # Order 2: Rahul's active Preparing order (cancellable)
    preparing_order = Order(
        order_code="BLK-ORD-1002",
        customer_id=rahul_profile.id,
        status="Preparing",
        payment_method="UPI",
        payment_status="Paid",
        subtotal=60.0,
        delivery_fee=15.0,
        discount_amount=0.0,
        total_amount=75.0,
        delivery_address="Flat 402, Baner, Pune",
        placed_at=now - timedelta(minutes=3),
        is_delayed=True,
    )
    commerce_db.add(preparing_order)
    commerce_db.flush()
    commerce_db.add_all([
        OrderItem(
            order_id=preparing_order.id,
            product_id=milk.id,
            product_name=milk.name,
            unit=milk.unit,
            quantity=1,
            unit_price=60.0,
            total_price=60.0,
            image_url=milk.image_url,
        ),
        DeliveryInfo(
            order_id=preparing_order.id,
            partner_name="Vikram Joshi",
            partner_phone="+91 90000 22222",
            dark_store_name="Baner Dark Store #4",
            eta_minutes=18,
            current_status_note="Packing your order.",
            delay_reason="High order volume near Baner.",
        ),
    ])

    # Order 3: Priya's order (must be isolated from Rahul)
    priya_order = Order(
        order_code="BLK-ORD-2001",
        customer_id=priya_profile.id,
        status="Delivered",
        payment_method="Card",
        payment_status="Paid",
        subtotal=60.0,
        delivery_fee=0.0,
        discount_amount=0.0,
        total_amount=60.0,
        delivery_address="Satellite, Ahmedabad",
        placed_at=now - timedelta(days=2),
    )
    commerce_db.add(priya_order)
    commerce_db.commit()

    # Seed one refund for Rahul's delivered order
    refund = Refund(
        refund_code="BLK-REF-5501",
        order_id=delivered_order.id,
        customer_id=rahul_profile.id,
        payment_method="UPI",
        amount=45.0,
        reason="Damaged bread",
        status="Processing",
        estimated_completion_at=now + timedelta(days=2),
    )
    commerce_db.add(refund)
    commerce_db.commit()

    yield {
        "app_db": app_db,
        "commerce_db": commerce_db,
        "rahul": rahul,
        "priya": priya,
    }

    app_db.close()
    commerce_db.close()


def test_classify_intent_variants():
    assert classify_intent("Hi") == "greeting"
    assert classify_intent("I received my order, but some items are missing.") == "missing_item"
    assert classify_intent("I received the wrong product") == "wrong_item"
    assert classify_intent("I want to cancel my order") == "cancel_order"
    assert classify_intent("Where is my refund?") == "refund_status"
    assert classify_intent("My order is delayed") == "delivery_issue"
    assert classify_intent("The milk is expired") == "product_quality"
    assert classify_intent("I want to talk to a human agent") == "human_escalation"
    assert classify_intent("What is your refund policy?") == "policy_question"


def test_cross_customer_order_isolation(test_dbs):
    app_db = test_dbs["app_db"]
    commerce_db = test_dbs["commerce_db"]
    rahul = test_dbs["rahul"]

    conv = Conversation(user_id=rahul.id, status="active")
    app_db.add(conv)
    app_db.commit()

    orch = HybridIntentOrchestrator(db=app_db, commerce_db=commerce_db)
    res = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="Check status of BLK-ORD-2001",
        history=[],
    )
    assert res.intent == "order_access_denied"
    assert res.order_code is None
    assert "cannot" in res.answer.lower() or "can't" in res.answer.lower()


def test_cancellation_requires_explicit_confirmation(test_dbs):
    app_db = test_dbs["app_db"]
    commerce_db = test_dbs["commerce_db"]
    rahul = test_dbs["rahul"]

    conv = Conversation(user_id=rahul.id, order_code="BLK-ORD-1002", status="active")
    app_db.add(conv)
    app_db.commit()

    orch = HybridIntentOrchestrator(db=app_db, commerce_db=commerce_db)

    # Step 1: Ask to cancel without confirmation -> must NOT mutate order status
    res1 = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="I want to cancel my order",
        history=[],
    )
    assert res1.intent == "cancel_order"
    assert res1.requires_confirmation is True
    order_before = commerce_db.query(Order).filter(Order.order_code == "BLK-ORD-1002").first()
    assert order_before.status == "Preparing"

    # Step 2: Explicitly confirm cancellation -> updates status & creates simulated refund
    res2 = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="Yes, confirm cancellation",
        history=[{"role": "assistant", "content": res1.answer}],
        action_id="confirm_cancel_order",
        confirmed=True,
    )
    assert res2.intent == "cancel_order"
    assert res2.requires_confirmation is False
    order_after = commerce_db.query(Order).filter(Order.order_code == "BLK-ORD-1002").first()
    assert order_after.status == "Cancelled"
    assert len(res2.refund_details) == 1
    assert res2.refund_details[0]["amount"] == 75.0


def test_cannot_cancel_delivered_order(test_dbs):
    app_db = test_dbs["app_db"]
    commerce_db = test_dbs["commerce_db"]
    rahul = test_dbs["rahul"]

    conv = Conversation(user_id=rahul.id, order_code="BLK-ORD-1001", status="active")
    app_db.add(conv)
    app_db.commit()

    orch = HybridIntentOrchestrator(db=app_db, commerce_db=commerce_db)
    res = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="Please cancel my order",
        history=[],
        confirmed=True,
    )
    assert res.intent == "cancel_order"
    assert "cannot be cancelled" in res.answer.lower()
    order = commerce_db.query(Order).filter(Order.order_code == "BLK-ORD-1001").first()
    assert order.status == "Delivered"


def test_missing_item_multiturn_and_real_ticket_creation(test_dbs):
    app_db = test_dbs["app_db"]
    commerce_db = test_dbs["commerce_db"]
    rahul = test_dbs["rahul"]

    conv = Conversation(user_id=rahul.id, order_code="BLK-ORD-1001", status="active")
    app_db.add(conv)
    app_db.commit()

    orch = HybridIntentOrchestrator(db=app_db, commerce_db=commerce_db)

    # Turn 1: report missing item -> returns selectable items from order
    r1 = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="One item is missing from my order",
        history=[],
    )
    assert r1.intent == "missing_item"
    assert len(r1.selectable_items) == 2

    # Turn 2: mention "milk" -> resolves to Amul Taaza Toned Milk
    r2 = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="Milk",
        history=[{"role": "assistant", "content": r1.answer}],
    )
    assert r2.intent == "missing_item"
    assert "Amul Taaza Toned Milk" in r2.answer

    # Turn 3: request refund ticket -> creates real Ticket in DB with order_code
    r3 = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="Please raise a refund ticket for missing Amul Taaza Toned Milk.",
        history=[{"role": "assistant", "content": r2.answer}],
        action_id="request_refund_ticket",
        selected_items=["Amul Taaza Toned Milk"],
    )
    assert r3.ticket_number is not None
    assert r3.needs_escalation is True
    ticket = app_db.query(Ticket).filter(Ticket.ticket_number == r3.ticket_number).first()
    assert ticket is not None
    assert ticket.order_code == "BLK-ORD-1001"
    assert ticket.conversation_id == conv.id


def test_refund_status_reads_structured_db(test_dbs):
    app_db = test_dbs["app_db"]
    commerce_db = test_dbs["commerce_db"]
    rahul = test_dbs["rahul"]

    conv = Conversation(user_id=rahul.id, order_code="BLK-ORD-1001", status="active")
    app_db.add(conv)
    app_db.commit()

    orch = HybridIntentOrchestrator(db=app_db, commerce_db=commerce_db)
    res = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="Check my refund status",
        history=[],
    )
    assert res.intent == "refund_status"
    assert len(res.refund_details) == 1
    assert res.refund_details[0]["refund_code"] == "BLK-REF-5501"
    assert "BLK-REF-5501" in res.answer


def test_policy_question_fallback_returns_real_citations(test_dbs):
    app_db = test_dbs["app_db"]
    commerce_db = test_dbs["commerce_db"]
    rahul = test_dbs["rahul"]

    conv = Conversation(user_id=rahul.id, status="active")
    app_db.add(conv)
    app_db.commit()

    # Simulate RAG pipeline unavailable (e.g., ChromaDB/Ollama down)
    def _failing_rag(_q, _h, _cid):
        raise RuntimeError("ChromaDB offline")

    orch = HybridIntentOrchestrator(db=app_db, commerce_db=commerce_db, rag_runner=_failing_rag)
    res = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="What is your return and refund policy?",
        history=[],
    )
    assert res.intent == "policy_question"
    assert len(res.citations) >= 1
    assert any("Returns" in c["document_title"] or "Refund" in c["document_title"] for c in res.citations)


def test_human_escalation_creates_real_ticket(test_dbs):
    app_db = test_dbs["app_db"]
    commerce_db = test_dbs["commerce_db"]
    rahul = test_dbs["rahul"]

    conv = Conversation(user_id=rahul.id, order_code="BLK-ORD-1001", status="active")
    app_db.add(conv)
    app_db.commit()

    orch = HybridIntentOrchestrator(db=app_db, commerce_db=commerce_db)
    res = orch.handle_message(
        user=rahul,
        conversation=conv,
        message="I want to speak to a human agent",
        history=[],
    )
    assert res.intent == "human_escalation"
    assert res.needs_escalation is True
    assert res.ticket_number is not None
    ticket = app_db.query(Ticket).filter(Ticket.ticket_number == res.ticket_number).first()
    assert ticket is not None
    assert ticket.category == "escalation"
    assert ticket.order_code == "BLK-ORD-1001"


def test_build_welcome_message_with_order():
    welcome = build_welcome_message(
        first_name="Rahul",
        order_data={
            "order_code": "BLK-ORD-1001",
            "status": "Delivered",
            "placed_at": "2027-01-01T10:00:00",
            "total_amount": 105.0,
            "payment_method": "UPI",
            "payment_status": "Paid",
            "item_count": 2,
            "is_delayed": False,
            "can_cancel": False,
            "delivery": None,
            "items": [],
            "available_actions": [{"id": "missing_item", "label": "I received an incomplete order"}],
        },
        has_orders=True,
    )
    assert "Hi Rahul!" in welcome["answer"]
    assert "BLK-ORD-1001" in welcome["answer"]
    assert welcome["quick_replies"][0]["id"] == "missing_item"


def test_local_policy_search_finds_cancellation_guidance():
    hits = search_local_policies("cancel order before dispatch", top_k=3)
    assert len(hits) >= 1
    assert hits[0]["excerpt"]
