"""SQLAlchemy models for the separate commerce demo database (commerce_demo.db).

Stores Blinkit-style quick-commerce demo data:
- Customer profiles (linked to supportrag.db users via auth_username)
- Products catalog
- Orders & order line items
- Payments & refunds
- Delivery partner & tracking information
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.commerce_db import CommerceBase


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CustomerProfile(CommerceBase):
    __tablename__ = "customer_profiles"

    id = Column(Integer, primary_key=True, index=True)
    customer_code = Column(String(40), unique=True, nullable=False, index=True)
    auth_username = Column(String(100), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    phone = Column(String(30), nullable=False)
    address_line = Column(String(300), nullable=False)
    city = Column(String(100), nullable=False)
    state = Column(String(100), nullable=False)
    pincode = Column(String(20), nullable=False)
    membership_tier = Column(String(40), default="Standard", nullable=False)
    wallet_balance = Column(Float, default=0.0, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utc_now)

    orders = relationship("Order", back_populates="customer", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="customer", cascade="all, delete-orphan")
    refunds = relationship("Refund", back_populates="customer", cascade="all, delete-orphan")


class Product(CommerceBase):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    brand = Column(String(100), nullable=False)
    category = Column(String(100), nullable=False, index=True)
    unit = Column(String(50), nullable=False)
    price = Column(Float, nullable=False)
    mrp = Column(Float, nullable=False)
    image_url = Column(String(500), nullable=False)
    is_perishable = Column(Boolean, default=False, nullable=False)
    expiry_days = Column(Integer, default=30, nullable=False)


class Order(CommerceBase):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_code = Column(String(40), unique=True, nullable=False, index=True)
    customer_id = Column(
        Integer, ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status = Column(String(50), nullable=False, index=True)
    # Allowed statuses: Order Placed, Preparing, Out for Delivery, Delivered, Cancelled, Refund Processing
    payment_method = Column(String(50), nullable=False)
    payment_status = Column(String(50), nullable=False, default="Paid")
    subtotal = Column(Float, nullable=False)
    delivery_fee = Column(Float, nullable=False, default=0.0)
    discount_amount = Column(Float, nullable=False, default=0.0)
    total_amount = Column(Float, nullable=False)
    delivery_address = Column(String(400), nullable=False)
    placed_at = Column(DateTime, nullable=False, default=_utc_now)
    estimated_delivery_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    cancelled_at = Column(DateTime, nullable=True)
    cancellation_reason = Column(Text, nullable=True)
    is_delayed = Column(Boolean, default=False, nullable=False)

    customer = relationship("CustomerProfile", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    payments = relationship("Payment", back_populates="order", cascade="all, delete-orphan")
    refunds = relationship("Refund", back_populates="order", cascade="all, delete-orphan")
    delivery = relationship(
        "DeliveryInfo", back_populates="order", uselist=False, cascade="all, delete-orphan"
    )


class OrderItem(CommerceBase):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id = Column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    product_name = Column(String(200), nullable=False)
    unit = Column(String(50), nullable=False)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Float, nullable=False)
    total_price = Column(Float, nullable=False)
    image_url = Column(String(500), nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product")


class Payment(CommerceBase):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    payment_code = Column(String(40), unique=True, nullable=False, index=True)
    order_id = Column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id = Column(
        Integer, ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    method = Column(String(50), nullable=False)
    amount = Column(Float, nullable=False)
    status = Column(String(40), nullable=False)  # Success, Failed, Duplicate, Pending, Refunded
    transaction_ref = Column(String(100), nullable=False)
    paid_at = Column(DateTime, nullable=False, default=_utc_now)

    order = relationship("Order", back_populates="payments")
    customer = relationship("CustomerProfile", back_populates="payments")


class Refund(CommerceBase):
    __tablename__ = "refunds"

    id = Column(Integer, primary_key=True, index=True)
    refund_code = Column(String(40), unique=True, nullable=False, index=True)
    order_id = Column(
        Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id = Column(
        Integer, ForeignKey("customer_profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payment_method = Column(String(50), nullable=False)
    amount = Column(Float, nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(40), nullable=False)  # Initiated, Processing, Completed, Rejected
    estimated_completion_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=_utc_now)
    updated_at = Column(DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    order = relationship("Order", back_populates="refunds")
    customer = relationship("CustomerProfile", back_populates="refunds")


class DeliveryInfo(CommerceBase):
    __tablename__ = "delivery_info"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(
        Integer,
        ForeignKey("orders.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    partner_name = Column(String(120), nullable=False)
    partner_phone = Column(String(30), nullable=False)
    vehicle_type = Column(String(40), nullable=False, default="Electric Bike")
    dark_store_name = Column(String(150), nullable=False)
    eta_minutes = Column(Integer, nullable=True)
    current_status_note = Column(String(300), nullable=False)
    delay_reason = Column(String(250), nullable=True)
    proof_of_delivery_note = Column(String(250), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)

    order = relationship("Order", back_populates="delivery")
