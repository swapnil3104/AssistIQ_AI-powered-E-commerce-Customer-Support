"""Integration tests for Phase 4: Agent Queue, Admin Dashboard, and RBAC."""

from datetime import datetime, timezone
from pathlib import Path
import sys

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
from app.core.security import create_access_token
from app.main import app
from app.models import Conversation, Message, Ticket, User
from app.models.commerce import CustomerProfile, DeliveryInfo, Order, OrderItem, Product, Refund


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@pytest.fixture()
def phase4_env():
    """Spin up FastAPI TestClient with isolated in-memory app & commerce SQLite DBs."""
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

    customer = User(username="rahul.sharma", email="rahul@example.com", password_hash="x", role="customer")
    agent = User(username="agent.demo", email="agent@example.com", password_hash="x", role="agent")
    admin = User(username="admin.demo", email="admin@example.com", password_hash="x", role="admin")
    app_db.add_all([customer, agent, admin])
    app_db.commit()
    for u in (customer, agent, admin):
        app_db.refresh(u)

    conv = Conversation(user_id=customer.id, order_code="BLK-ORD-9001", status="active")
    app_db.add(conv)
    app_db.commit()
    app_db.refresh(conv)

    msg = Message(conversation_id=conv.id, sender_role="customer", content="My milk is missing from BLK-ORD-9001")
    app_db.add(msg)

    ticket = Ticket(
        ticket_number="SUP-2027-0001",
        conversation_id=conv.id,
        order_code="BLK-ORD-9001",
        customer_id=customer.id,
        category="missing_item",
        priority="high",
        status="open",
        subject="Missing Amul Milk 1L in BLK-ORD-9001",
        summary="Customer reported Amul Milk 1L missing after delivery.",
    )
    app_db.add(ticket)
    app_db.commit()
    app_db.refresh(ticket)

    profile = CustomerProfile(
        customer_code="BLK-CUST-10245",
        auth_username="rahul.sharma",
        full_name="Rahul Sharma",
        email="rahul@example.com",
        phone="+91 98765 43210",
        address_line="Baner",
        city="Pune",
        state="Maharashtra",
        pincode="411045",
    )
    commerce_db.add(profile)
    commerce_db.flush()

    prod = Product(
        sku="SKU-MILK-1",
        name="Amul Taaza Toned Milk",
        brand="Amul",
        category="Dairy",
        unit="1 L",
        price=56.0,
        mrp=60.0,
        image_url="https://example.com/milk.png",
    )
    commerce_db.add(prod)
    commerce_db.flush()

    order = Order(
        order_code="BLK-ORD-9001",
        customer_id=profile.id,
        status="Delivered",
        payment_method="UPI",
        payment_status="Paid",
        subtotal=112.0,
        delivery_fee=0.0,
        discount_amount=0.0,
        total_amount=112.0,
        delivery_address="Baner, Pune",
        placed_at=_utc_now(),
        delivered_at=_utc_now(),
        is_delayed=False,
    )
    commerce_db.add(order)
    commerce_db.flush()

    commerce_db.add(
        OrderItem(
            order_id=order.id,
            product_id=prod.id,
            product_name=prod.name,
            unit=prod.unit,
            quantity=2,
            unit_price=56.0,
            total_price=112.0,
            image_url=prod.image_url,
        )
    )
    commerce_db.add(
        DeliveryInfo(
            order_id=order.id,
            partner_name="Ramesh K.",
            partner_phone="+91 90000 11111",
            vehicle_type="EV Scooter",
            dark_store_name="Baner Dark Store #4",
            eta_minutes=0,
            current_status_note="Delivered at door",
        )
    )
    commerce_db.add(
        Refund(
            refund_code="BLK-REF-5001",
            order_id=order.id,
            customer_id=profile.id,
            payment_method="UPI",
            amount=56.0,
            reason="Missing item refund",
            status="Processing",
        )
    )
    commerce_db.commit()

    def _override_db():
        yield app_db

    def _override_commerce_db():
        yield commerce_db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_commerce_db] = _override_commerce_db

    client = TestClient(app)
    tokens = {
        "customer": create_access_token(customer.username),
        "agent": create_access_token(agent.username),
        "admin": create_access_token(admin.username),
    }
    try:
        yield {
            "client": client,
            "tokens": tokens,
            "ticket_id": ticket.id,
            "agent_id": agent.id,
            "customer_id": customer.id,
        }
    finally:
        app.dependency_overrides.clear()
        app_db.close()
        commerce_db.close()


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_customer_blocked_from_agent_and_admin_endpoints(phase4_env):
    client = phase4_env["client"]
    cust_headers = _auth(phase4_env["tokens"]["customer"])

    for path in (
        "/agent/tickets",
        "/agent/agents",
        "/agent/orders/BLK-ORD-9001",
        "/admin/conversations",
        "/admin/commerce/overview",
        "/admin/commerce/customers",
        "/admin/commerce/refunds",
    ):
        resp = client.get(path, headers=cust_headers)
        assert resp.status_code == 403, f"Expected 403 for {path}, got {resp.status_code}"


def test_agent_queue_order_context_and_internal_note_privacy(phase4_env):
    client = phase4_env["client"]
    agent_headers = _auth(phase4_env["tokens"]["agent"])
    cust_headers = _auth(phase4_env["tokens"]["customer"])
    ticket_id = phase4_env["ticket_id"]
    agent_id = phase4_env["agent_id"]

    # List queue & agent directory
    queue_resp = client.get("/agent/tickets", headers=agent_headers)
    assert queue_resp.status_code == 200
    assert queue_resp.json()["count"] == 1
    assert queue_resp.json()["tickets"][0]["order_code"] == "BLK-ORD-9001"

    dir_resp = client.get("/agent/agents", headers=agent_headers)
    assert dir_resp.status_code == 200
    usernames = {a["username"] for a in dir_resp.json()["agents"]}
    assert {"agent.demo", "admin.demo"}.issubset(usernames)

    # Agent inspects linked order context
    order_resp = client.get("/agent/orders/BLK-ORD-9001", headers=agent_headers)
    assert order_resp.status_code == 200
    assert order_resp.json()["customer"]["customer_code"] == "BLK-CUST-10245"
    assert order_resp.json()["refunds"][0]["refund_code"] == "BLK-REF-5001"

    # Agent assigns ticket and updates status
    patch_resp = client.patch(
        f"/agent/tickets/{ticket_id}",
        headers=agent_headers,
        json={"assigned_agent_id": agent_id, "status": "in_progress", "note": "Checking dark store CCTV"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "in_progress"

    # Agent posts one customer-visible reply and one internal note
    assert (
        client.post(
            f"/tickets/{ticket_id}/comments",
            headers=agent_headers,
            json={"body": "We are reviewing your missing milk report.", "visibility": "customer"},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/tickets/{ticket_id}/comments",
            headers=agent_headers,
            json={"body": "Internal: check refund eligibility manually.", "visibility": "agent"},
        ).status_code
        == 201
    )

    # Customer MUST NOT see internal agent notes
    cust_detail = client.get(f"/tickets/{ticket_id}", headers=cust_headers)
    assert cust_detail.status_code == 200
    cust_bodies = [c["body"] for c in cust_detail.json()["comments"]]
    assert "We are reviewing your missing milk report." in cust_bodies
    assert all("Internal:" not in b for b in cust_bodies)
    assert all("CCTV" not in b for b in cust_bodies)

    # Agent DOES see internal notes
    agent_detail = client.get(f"/tickets/{ticket_id}", headers=agent_headers)
    assert agent_detail.status_code == 200
    agent_bodies = [c["body"] for c in agent_detail.json()["comments"]]
    assert any("Internal:" in b for b in agent_bodies)


def test_admin_commerce_and_conversations_endpoints(phase4_env):
    client = phase4_env["client"]
    admin_headers = _auth(phase4_env["tokens"]["admin"])
    agent_headers = _auth(phase4_env["tokens"]["agent"])

    # Agent blocked from admin-only endpoints
    assert client.get("/admin/commerce/overview", headers=agent_headers).status_code == 403
    assert client.get("/admin/conversations", headers=agent_headers).status_code == 403

    overview = client.get("/admin/commerce/overview", headers=admin_headers)
    assert overview.status_code == 200
    data = overview.json()
    assert data["total_customers"] == 1
    assert data["total_orders"] == 1
    assert data["total_refunds"] == 1
    assert data["total_refund_amount"] == 56.0
    assert data["is_demo_data"] is True

    customers = client.get("/admin/commerce/customers", headers=admin_headers)
    assert customers.status_code == 200
    assert customers.json()["customers"][0]["customer_code"] == "BLK-CUST-10245"

    refunds = client.get("/admin/commerce/refunds", headers=admin_headers)
    assert refunds.status_code == 200
    assert refunds.json()["refunds"][0]["refund_code"] == "BLK-REF-5001"
    assert refunds.json()["refunds"][0]["customer_name"] == "Rahul Sharma"

    convs = client.get("/admin/conversations", headers=admin_headers)
    assert convs.status_code == 200
    assert convs.json()["count"] == 1
    assert convs.json()["conversations"][0]["order_code"] == "BLK-ORD-9001"
    assert convs.json()["conversations"][0]["message_count"] == 1
