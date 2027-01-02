"""Phase 5 end-to-end API integration tests covering customer journeys, memory, and isolation."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from unittest.mock import patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.commerce_db import CommerceBase, get_commerce_db
from app.core.db import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import User
from app.models.commerce import (
    CustomerProfile,
    DeliveryInfo,
    Order,
    OrderItem,
    Payment,
    Product,
    Refund,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture()
def e2e_env():
    """Spin up FastAPI TestClient with isolated in-memory auth/support and commerce DBs."""
    app_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    commerce_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=app_engine)
    CommerceBase.metadata.create_all(bind=commerce_engine)

    AppSession = sessionmaker(bind=app_engine)
    CommerceSession = sessionmaker(bind=commerce_engine)

    app_db = AppSession()
    commerce_db = CommerceSession()

    rahul = User(
        username="rahul.sharma",
        email="rahul.sharma@example.com",
        password_hash=hash_password("BlinkitDemo@101"),
        role="customer",
        is_active=True,
    )
    priya = User(
        username="priya.patel",
        email="priya.patel@example.com",
        password_hash=hash_password("BlinkitDemo@102"),
        role="customer",
        is_active=True,
    )
    app_db.add_all([rahul, priya])
    app_db.commit()
    app_db.refresh(rahul)
    app_db.refresh(priya)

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
    delivered = Order(
        order_code="BLK-ORD-90101",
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
        delivered_at=now - timedelta(days=1) + timedelta(minutes=11),
    )
    commerce_db.add(delivered)
    commerce_db.flush()
    commerce_db.add_all(
        [
            OrderItem(
                order_id=delivered.id,
                product_id=milk.id,
                product_name=milk.name,
                unit=milk.unit,
                quantity=1,
                unit_price=60.0,
                total_price=60.0,
                image_url=milk.image_url,
            ),
            OrderItem(
                order_id=delivered.id,
                product_id=bread.id,
                product_name=bread.name,
                unit=bread.unit,
                quantity=1,
                unit_price=45.0,
                total_price=45.0,
                image_url=bread.image_url,
            ),
            DeliveryInfo(
                order_id=delivered.id,
                partner_name="Rohan Deshmukh",
                partner_phone="+91 90000 11111",
                vehicle_type="EV Scooter",
                dark_store_name="Baner Dark Store #4",
                eta_minutes=0,
                current_status_note="Delivered at door.",
            ),
            Payment(
                payment_code="BLK-PAY-90101",
                order_id=delivered.id,
                customer_id=rahul_profile.id,
                method="UPI",
                amount=105.0,
                status="Paid",
                transaction_ref="UPI-TXN-90101",
                paid_at=now - timedelta(days=1),
            ),
            Refund(
                refund_code="BLK-REF-90101",
                order_id=delivered.id,
                customer_id=rahul_profile.id,
                payment_method="UPI",
                amount=45.0,
                reason="Damaged bread",
                status="Processing",
                estimated_completion_at=now + timedelta(days=2),
            ),
        ]
    )

    # Order 2: Rahul's delayed Preparing order (eligible for cancellation)
    preparing = Order(
        order_code="BLK-ORD-90103",
        customer_id=rahul_profile.id,
        status="Preparing",
        payment_method="UPI",
        payment_status="Paid",
        subtotal=60.0,
        delivery_fee=15.0,
        discount_amount=0.0,
        total_amount=75.0,
        delivery_address="Flat 402, Baner, Pune",
        placed_at=now - timedelta(minutes=8),
        is_delayed=True,
    )
    commerce_db.add(preparing)
    commerce_db.flush()
    commerce_db.add_all(
        [
            OrderItem(
                order_id=preparing.id,
                product_id=milk.id,
                product_name=milk.name,
                unit=milk.unit,
                quantity=1,
                unit_price=60.0,
                total_price=60.0,
                image_url=milk.image_url,
            ),
            DeliveryInfo(
                order_id=preparing.id,
                partner_name="Vikram Joshi",
                partner_phone="+91 90000 22222",
                vehicle_type="EV Scooter",
                dark_store_name="Baner Dark Store #4",
                eta_minutes=19,
                current_status_note="Packing at dark store.",
                delay_reason="Heavy traffic near Baner junction.",
            ),
            Payment(
                payment_code="BLK-PAY-90103",
                order_id=preparing.id,
                customer_id=rahul_profile.id,
                method="UPI",
                amount=75.0,
                status="Paid",
                transaction_ref="UPI-TXN-90103",
                paid_at=now - timedelta(minutes=8),
            ),
        ]
    )

    # Order 3: Priya's order (must be isolated from Rahul)
    priya_order = Order(
        order_code="BLK-ORD-90106",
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

    def _override_db():
        yield app_db

    def _override_commerce_db():
        yield commerce_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_commerce_db] = _override_commerce_db

    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()
        app_db.close()
        commerce_db.close()


def _login(client: TestClient, username: str, password: str) -> dict:
    resp = client.post("/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_unauthenticated_access_blocked(e2e_env):
    client = e2e_env
    for method, path in (
        ("GET", "/commerce/me"),
        ("GET", "/commerce/orders"),
        ("GET", "/commerce/refunds"),
        ("GET", "/chat/conversations"),
        ("GET", "/tickets"),
    ):
        resp = client.request(method, path)
        assert resp.status_code in (401, 403), f"{method} {path} returned {resp.status_code}"


def test_full_customer_orders_cancellation_and_refund_journey(e2e_env):
    client = e2e_env
    rahul_headers = _login(client, "rahul.sharma", "BlinkitDemo@101")
    priya_headers = _login(client, "priya.patel", "BlinkitDemo@102")

    # Profile and order list
    me = client.get("/commerce/me", headers=rahul_headers)
    assert me.status_code == 200
    assert me.json()["customer_code"] == "BLK-CUST-10245"
    assert me.json()["is_demo_data"] is True

    orders = client.get("/commerce/orders", headers=rahul_headers)
    assert orders.status_code == 200
    codes = {o["order_code"] for o in orders.json()["orders"]}
    assert codes == {"BLK-ORD-90101", "BLK-ORD-90103"}

    # Status filter
    delivered_only = client.get("/commerce/orders?status=Delivered", headers=rahul_headers)
    assert delivered_only.status_code == 200
    assert [o["order_code"] for o in delivered_only.json()["orders"]] == ["BLK-ORD-90101"]

    # Cross-customer order isolation
    assert client.get("/commerce/orders/BLK-ORD-90106", headers=rahul_headers).status_code == 403
    assert client.get("/commerce/orders/BLK-ORD-90101", headers=priya_headers).status_code == 403

    # Cancellation requires explicit confirmation=true
    unconfirmed = client.post(
        "/commerce/orders/BLK-ORD-90103/cancel",
        headers=rahul_headers,
        json={"confirmed": False},
    )
    assert unconfirmed.status_code == 400

    # Delivered order cannot be cancelled
    cancel_delivered = client.post(
        "/commerce/orders/BLK-ORD-90101/cancel",
        headers=rahul_headers,
        json={"confirmed": True, "reason": "Changed mind"},
    )
    assert cancel_delivered.status_code == 400

    # Eligible Preparing order cancels and initiates simulated refund
    cancel_ok = client.post(
        "/commerce/orders/BLK-ORD-90103/cancel",
        headers=rahul_headers,
        json={"confirmed": True, "reason": "Taking too long"},
    )
    assert cancel_ok.status_code == 200
    body = cancel_ok.json()
    assert body["order"]["status"] == "Cancelled"
    assert body["refund"] is not None
    assert body["refund"]["amount"] == 75.0
    assert body["is_demo_action"] is True

    # Refunds list reflects both seeded and newly created cancellation refund
    refunds = client.get("/commerce/refunds", headers=rahul_headers)
    assert refunds.status_code == 200
    assert refunds.json()["count"] == 2
    assert any(r["order_code"] == "BLK-ORD-90103" for r in refunds.json()["refunds"])


def test_chat_workflows_memory_citations_and_ticket_isolation(e2e_env):
    client = e2e_env
    rahul_headers = _login(client, "rahul.sharma", "BlinkitDemo@101")
    priya_headers = _login(client, "priya.patel", "BlinkitDemo@102")

    # 1. Start order-aware conversation attached to Delivered order
    conv_resp = client.post(
        "/chat/new-conversation",
        headers=rahul_headers,
        json={"order_code": "BLK-ORD-90101"},
    )
    assert conv_resp.status_code == 200
    conv_data = conv_resp.json()
    conv_id = conv_data["conversation_id"]
    assert conv_data["order_code"] == "BLK-ORD-90101"
    assert "Hi Rahul!" in conv_data["answer"]
    action_ids = {a["id"] for a in conv_data["quick_replies"]}
    assert "missing_item" in action_ids
    assert "cancel_order" not in action_ids

    # 2. Wrong item workflow keeps attached order context from conversation memory
    wrong_item = client.post(
        "/chat/message",
        headers=rahul_headers,
        json={
            "conversation_id": conv_id,
            "message": "I received the wrong item in my order",
        },
    )
    assert wrong_item.status_code == 200
    assert wrong_item.json()["intent"] == "wrong_item"
    assert wrong_item.json()["order_code"] == "BLK-ORD-90101"
    assert len(wrong_item.json()["selectable_items"]) == 2

    # 3. Report product quality -> creates real ticket linked to conversation and order
    quality = client.post(
        "/chat/message",
        headers=rahul_headers,
        json={
            "conversation_id": conv_id,
            "message": "The milk was expired when it arrived",
            "selected_items": ["Amul Taaza Toned Milk"],
            "action_id": "report_quality_ticket",
        },
    )
    assert quality.status_code == 200
    assert quality.json()["intent"] == "product_quality"

    # 4. Delivery problem on delayed order via order switch (PATCH /chat/{id}/order)
    attach = client.patch(
        f"/chat/{conv_id}/order",
        headers=rahul_headers,
        json={"order_code": "BLK-ORD-90103"},
    )
    assert attach.status_code == 200
    assert attach.json()["order_code"] == "BLK-ORD-90103"

    delivery = client.post(
        "/chat/message",
        headers=rahul_headers,
        json={
            "conversation_id": conv_id,
            "message": "Why is my order delayed?",
        },
    )
    assert delivery.status_code == 200
    assert delivery.json()["intent"] == "delivery_issue"
    assert "Heavy traffic" in delivery.json()["answer"] or "Vikram Joshi" in delivery.json()["answer"]

    # 5. Policy question falls back cleanly to local Docs/policies with citations when RAG is offline
    with patch("app.api.routes_chat._run_rag_pipeline", side_effect=RuntimeError("ChromaDB offline")):
        policy = client.post(
            "/chat/message",
            headers=rahul_headers,
            json={
                "conversation_id": conv_id,
                "message": "What is your refund and return policy?",
            },
        )
    assert policy.status_code == 200
    assert policy.json()["intent"] == "policy_question"
    assert len(policy.json()["citations"]) >= 1

    # 6. Explicit human escalation creates a real ticket in DB
    esc = client.post(
        "/chat/message",
        headers=rahul_headers,
        json={
            "conversation_id": conv_id,
            "message": "Please connect me to a human support agent",
        },
    )
    assert esc.status_code == 200
    ticket_number = esc.json()["ticket_number"]
    assert ticket_number is not None
    assert esc.json()["needs_escalation"] is True

    # 7. Customer sees ticket and Priya cannot access Rahul's conversation or ticket
    my_tickets = client.get("/tickets", headers=rahul_headers)
    assert my_tickets.status_code == 200
    matching = [t for t in my_tickets.json()["tickets"] if t["ticket_number"] == ticket_number]
    assert len(matching) == 1
    ticket_id = matching[0]["id"]
    assert matching[0]["order_code"] == "BLK-ORD-90103"

    assert client.get(f"/tickets/{ticket_id}", headers=priya_headers).status_code in (403, 404)
    assert client.get(f"/chat/history/{conv_id}", headers=priya_headers).status_code == 404

    iso = client.post(f"/chat/{conv_id}/check-isolation", headers=priya_headers)
    assert iso.status_code == 200
    assert iso.json()["isolated"] is True
    assert iso.json()["access_granted"] is False
