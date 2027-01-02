"""Verify commerce_demo.db and supportrag.db contents and print a credentials summary."""
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.commerce_db import CommerceSessionLocal
from app.core.db import SessionLocal
from app.core.security import verify_password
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
from scripts.seed_demo_customers import DEMO_CUSTOMERS

def main():
    auth_db = SessionLocal()
    comm_db = CommerceSessionLocal()
    try:
        print("=== SUPPORT DB (supportrag.db) ===")
        print("Total users:", auth_db.query(User).count())
        verified = 0
        for spec in DEMO_CUSTOMERS:
            u = auth_db.query(User).filter(User.username == spec["username"]).first()
            if u and verify_password(spec["password"], u.password_hash):
                verified += 1
            else:
                print("FAILED VERIFY:", spec["username"])
        print(f"Demo login credentials verified: {verified}/{len(DEMO_CUSTOMERS)}")

        print("\n=== COMMERCE DB (commerce_demo.db) ===")
        print("customer_profiles:", comm_db.query(CustomerProfile).count())
        print("products:", comm_db.query(Product).count())
        print("orders:", comm_db.query(Order).count())
        print("order_items:", comm_db.query(OrderItem).count())
        print("payments:", comm_db.query(Payment).count())
        print("refunds:", comm_db.query(Refund).count())
        print("delivery_info:", comm_db.query(DeliveryInfo).count())

        print("\n=== ORDER STATUS BREAKDOWN ===")
        from collections import Counter
        statuses = Counter(o.status for o in comm_db.query(Order).all())
        for k, v in sorted(statuses.items()):
            print(f"  {k}: {v}")

        print("\n=== CUSTOMER -> ORDERS SUMMARY ===")
        for spec in DEMO_CUSTOMERS:
            c = comm_db.query(CustomerProfile).filter(CustomerProfile.customer_code == spec["customer_code"]).first()
            orders = comm_db.query(Order).filter(Order.customer_id == c.id).order_by(Order.placed_at.desc()).all()
            o_str = ", ".join(f"{o.order_code} ({o.status})" for o in orders)
            print(f"{spec['customer_code']} | {spec['username']} | {spec['password']} | {spec['city']} | {o_str}")
    finally:
        auth_db.close()
        comm_db.close()

if __name__ == "__main__":
    main()
