"""Seed a separate Blinkit-style commerce database (commerce_demo.db) with 20 demo
customers, realistic products, orders, payments, refunds, and delivery details,
AND create 20 matching login accounts in AssistIQ's main auth database (supportrag.db).

Usage (from backend/):
    python scripts/seed_demo_customers.py

Idempotent: safe to re-run without duplicating customers, users, products, or orders.
Note: Demo credentials are for local testing only. Do NOT use in production.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

# Ensure backend/ is importable when executed directly
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func

from app.core.commerce_db import CommerceBase, CommerceSessionLocal, commerce_engine
from app.core.db import Base, SessionLocal, engine
from app.core.security import hash_password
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


# ---------------------------------------------------------------------------
# 20 Realistic Demo Customers & Login Credentials
# ---------------------------------------------------------------------------
DEMO_CUSTOMERS = [
    {
        "customer_code": "BLK-CUST-10245",
        "username": "rahul.sharma",
        "password": "BlinkitDemo@101",
        "full_name": "Rahul Sharma",
        "email": "rahul.sharma@example.com",
        "phone": "+91 98765 43210",
        "address_line": "Flat 402, Green Valley Residency, Baner",
        "city": "Pune",
        "state": "Maharashtra",
        "pincode": "411045",
        "membership_tier": "Gold",
        "wallet_balance": 320.0,
    },
    {
        "customer_code": "BLK-CUST-10246",
        "username": "priya.patel",
        "password": "BlinkitDemo@102",
        "full_name": "Priya Patel",
        "email": "priya.patel@example.com",
        "phone": "+91 98234 56781",
        "address_line": "B-12, Shanti Heights, Satellite",
        "city": "Ahmedabad",
        "state": "Gujarat",
        "pincode": "380015",
        "membership_tier": "Standard",
        "wallet_balance": 150.0,
    },
    {
        "customer_code": "BLK-CUST-10247",
        "username": "arjun.mehta",
        "password": "BlinkitDemo@103",
        "full_name": "Arjun Mehta",
        "email": "arjun.mehta@example.com",
        "phone": "+91 98111 22334",
        "address_line": "14, Maple Towers, DLF Phase 3",
        "city": "Gurugram",
        "state": "Haryana",
        "pincode": "122002",
        "membership_tier": "Gold",
        "wallet_balance": 540.0,
    },
    {
        "customer_code": "BLK-CUST-10248",
        "username": "sneha.iyer",
        "password": "BlinkitDemo@104",
        "full_name": "Sneha Iyer",
        "email": "sneha.iyer@example.com",
        "phone": "+91 98450 67892",
        "address_line": "27, Palm Grove, Indiranagar 100ft Rd",
        "city": "Bengaluru",
        "state": "Karnataka",
        "pincode": "560038",
        "membership_tier": "Gold",
        "wallet_balance": 210.0,
    },
    {
        "customer_code": "BLK-CUST-10249",
        "username": "vikram.singh",
        "password": "BlinkitDemo@105",
        "full_name": "Vikram Singh",
        "email": "vikram.singh@example.com",
        "phone": "+91 99100 44556",
        "address_line": "C-88, Sector 62, Noida",
        "city": "Noida",
        "state": "Uttar Pradesh",
        "pincode": "201309",
        "membership_tier": "Standard",
        "wallet_balance": 75.0,
    },
    {
        "customer_code": "BLK-CUST-10250",
        "username": "ananya.verma",
        "password": "BlinkitDemo@106",
        "full_name": "Ananya Verma",
        "email": "ananya.verma@example.com",
        "phone": "+91 98990 11223",
        "address_line": "9, Lotus Enclave, Malviya Nagar",
        "city": "Jaipur",
        "state": "Rajasthan",
        "pincode": "302017",
        "membership_tier": "Standard",
        "wallet_balance": 0.0,
    },
    {
        "customer_code": "BLK-CUST-10251",
        "username": "rohan.kulkarni",
        "password": "BlinkitDemo@107",
        "full_name": "Rohan Kulkarni",
        "email": "rohan.kulkarni@example.com",
        "phone": "+91 97654 88990",
        "address_line": "Flat 903, Skyline Apt, Powai",
        "city": "Mumbai",
        "state": "Maharashtra",
        "pincode": "400076",
        "membership_tier": "Gold",
        "wallet_balance": 480.0,
    },
    {
        "customer_code": "BLK-CUST-10252",
        "username": "kavya.nair",
        "password": "BlinkitDemo@108",
        "full_name": "Kavya Nair",
        "email": "kavya.nair@example.com",
        "phone": "+91 98470 33445",
        "address_line": "18, Marine Drive Courtyard, Ernakulam",
        "city": "Kochi",
        "state": "Kerala",
        "pincode": "682031",
        "membership_tier": "Standard",
        "wallet_balance": 95.0,
    },
    {
        "customer_code": "BLK-CUST-10253",
        "username": "aditya.reddy",
        "password": "BlinkitDemo@109",
        "full_name": "Aditya Reddy",
        "email": "aditya.reddy@example.com",
        "phone": "+91 98480 55667",
        "address_line": "Plot 45, Jubilee Hills Rd 36",
        "city": "Hyderabad",
        "state": "Telangana",
        "pincode": "500033",
        "membership_tier": "Gold",
        "wallet_balance": 610.0,
    },
    {
        "customer_code": "BLK-CUST-10254",
        "username": "meera.joshi",
        "password": "BlinkitDemo@110",
        "full_name": "Meera Joshi",
        "email": "meera.joshi@example.com",
        "phone": "+91 98220 77889",
        "address_line": "301, Oakwood Residency, Kothrud",
        "city": "Pune",
        "state": "Maharashtra",
        "pincode": "411038",
        "membership_tier": "Standard",
        "wallet_balance": 120.0,
    },
    {
        "customer_code": "BLK-CUST-10255",
        "username": "karan.malhotra",
        "password": "BlinkitDemo@111",
        "full_name": "Karan Malhotra",
        "email": "karan.malhotra@example.com",
        "phone": "+91 98102 99001",
        "address_line": "H-52, Greater Kailash Part 2",
        "city": "New Delhi",
        "state": "Delhi",
        "pincode": "110048",
        "membership_tier": "Gold",
        "wallet_balance": 350.0,
    },
    {
        "customer_code": "BLK-CUST-10256",
        "username": "divya.menon",
        "password": "BlinkitDemo@112",
        "full_name": "Divya Menon",
        "email": "divya.menon@example.com",
        "phone": "+91 98401 23456",
        "address_line": "11, Besant Nagar 2nd Ave",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "pincode": "600090",
        "membership_tier": "Standard",
        "wallet_balance": 45.0,
    },
    {
        "customer_code": "BLK-CUST-10257",
        "username": "siddharth.das",
        "password": "BlinkitDemo@113",
        "full_name": "Siddharth Das",
        "email": "siddharth.das@example.com",
        "phone": "+91 98300 66778",
        "address_line": "7B, Park Circus Greens, Salt Lake",
        "city": "Kolkata",
        "state": "West Bengal",
        "pincode": "700091",
        "membership_tier": "Standard",
        "wallet_balance": 200.0,
    },
    {
        "customer_code": "BLK-CUST-10258",
        "username": "pooja.gupta",
        "password": "BlinkitDemo@114",
        "full_name": "Pooja Gupta",
        "email": "pooja.gupta@example.com",
        "phone": "+91 99350 88776",
        "address_line": "22, Gomti Nagar Extension",
        "city": "Lucknow",
        "state": "Uttar Pradesh",
        "pincode": "226010",
        "membership_tier": "Standard",
        "wallet_balance": 80.0,
    },
    {
        "customer_code": "BLK-CUST-10259",
        "username": "nikhil.bansal",
        "password": "BlinkitDemo@115",
        "full_name": "Nikhil Bansal",
        "email": "nikhil.bansal@example.com",
        "phone": "+91 98761 33221",
        "address_line": "House 104, Sector 17-C",
        "city": "Chandigarh",
        "state": "Chandigarh",
        "pincode": "160017",
        "membership_tier": "Gold",
        "wallet_balance": 430.0,
    },
    {
        "customer_code": "BLK-CUST-10260",
        "username": "ritika.kapoor",
        "password": "BlinkitDemo@116",
        "full_name": "Ritika Kapoor",
        "email": "ritika.kapoor@example.com",
        "phone": "+91 98930 44332",
        "address_line": "502, Vijay Nagar Square Towers",
        "city": "Indore",
        "state": "Madhya Pradesh",
        "pincode": "452010",
        "membership_tier": "Standard",
        "wallet_balance": 60.0,
    },
    {
        "customer_code": "BLK-CUST-10261",
        "username": "manish.tiwari",
        "password": "BlinkitDemo@117",
        "full_name": "Manish Tiwari",
        "email": "manish.tiwari@example.com",
        "phone": "+91 94250 55443",
        "address_line": "31, Arera Colony E-4",
        "city": "Bhopal",
        "state": "Madhya Pradesh",
        "pincode": "462016",
        "membership_tier": "Standard",
        "wallet_balance": 190.0,
    },
    {
        "customer_code": "BLK-CUST-10262",
        "username": "ishita.desai",
        "password": "BlinkitDemo@118",
        "full_name": "Ishita Desai",
        "email": "ishita.desai@example.com",
        "phone": "+91 98251 66554",
        "address_line": "801, Riverfront View, Vesu",
        "city": "Surat",
        "state": "Gujarat",
        "pincode": "395007",
        "membership_tier": "Gold",
        "wallet_balance": 275.0,
    },
    {
        "customer_code": "BLK-CUST-10263",
        "username": "harsh.vardhan",
        "password": "BlinkitDemo@119",
        "full_name": "Harsh Vardhan",
        "email": "harsh.vardhan@example.com",
        "phone": "+91 98801 77665",
        "address_line": "64, HSR Layout Sector 2",
        "city": "Bengaluru",
        "state": "Karnataka",
        "pincode": "560102",
        "membership_tier": "Gold",
        "wallet_balance": 500.0,
    },
    {
        "customer_code": "BLK-CUST-10264",
        "username": "tanvi.choudhary",
        "password": "BlinkitDemo@120",
        "full_name": "Tanvi Choudhary",
        "email": "tanvi.choudhary@example.com",
        "phone": "+91 99280 88774",
        "address_line": "19, Vaishali Nagar Block D",
        "city": "Jaipur",
        "state": "Rajasthan",
        "pincode": "302021",
        "membership_tier": "Standard",
        "wallet_balance": 110.0,
    },
]


# ---------------------------------------------------------------------------
# Realistic Quick-Commerce Product Catalog (24 Products)
# ---------------------------------------------------------------------------
DEMO_PRODUCTS = [
    ("SKU-MLK-001", "Amul Taaza Toned Milk", "Amul", "Dairy & Breakfast", "1 L", 56.0, 58.0, True, 3),
    ("SKU-BRD-002", "Harvest Gold White Bread", "Harvest Gold", "Dairy & Breakfast", "400 g", 42.0, 45.0, True, 4),
    ("SKU-EGG-003", "Farm Fresh White Eggs", "Fresho", "Dairy & Breakfast", "12 pcs", 88.0, 96.0, True, 10),
    ("SKU-BTR-004", "Amul Salted Butter", "Amul", "Dairy & Breakfast", "100 g", 58.0, 60.0, True, 60),
    ("SKU-CRD-005", "Mother Dairy Classic Curd", "Mother Dairy", "Dairy & Breakfast", "400 g", 35.0, 35.0, True, 5),
    ("SKU-PNR-006", "Amul Malai Fresh Paneer", "Amul", "Dairy & Breakfast", "200 g", 92.0, 95.0, True, 7),
    ("SKU-VEG-007", "Fresh Hybrid Tomatoes", "Farm Fresh", "Fruits & Vegetables", "500 g", 24.0, 30.0, True, 4),
    ("SKU-VEG-008", "Red Onions", "Farm Fresh", "Fruits & Vegetables", "1 kg", 38.0, 45.0, True, 14),
    ("SKU-FRT-009", "Robusta Bananas", "Farm Fresh", "Fruits & Vegetables", "6 pcs", 34.0, 40.0, True, 4),
    ("SKU-FRT-010", "Shimla Apples", "Himalayan Fresh", "Fruits & Vegetables", "4 pcs", 145.0, 165.0, True, 10),
    ("SKU-SNK-011", "Lay's India's Magic Masala", "Lay's", "Snacks & Munchies", "90 g", 30.0, 30.0, False, 120),
    ("SKU-SNK-012", "Haldiram's Aloo Bhujia", "Haldiram's", "Snacks & Munchies", "200 g", 55.0, 60.0, False, 150),
    ("SKU-BEV-013", "Coca-Cola Zero Sugar", "Coca-Cola", "Cold Drinks & Juices", "750 ml", 40.0, 40.0, False, 180),
    ("SKU-BEV-014", "Tropicana Orange Juice", "Tropicana", "Cold Drinks & Juices", "1 L", 118.0, 130.0, False, 120),
    ("SKU-STA-015", "Aashirvaad Shudh Chakki Atta", "Aashirvaad", "Atta, Rice & Dal", "5 kg", 245.0, 275.0, False, 90),
    ("SKU-STA-016", "Tata Sampann Toor Dal", "Tata Sampann", "Atta, Rice & Dal", "1 kg", 168.0, 185.0, False, 180),
    ("SKU-STA-017", "India Gate Basmati Rice", "India Gate", "Atta, Rice & Dal", "1 kg", 115.0, 135.0, False, 365),
    ("SKU-OIL-018", "Fortune Sunlite Refined Oil", "Fortune", "Oil & Ghee", "1 L", 142.0, 160.0, False, 270),
    ("SKU-NDL-019", "Maggi 2-Minute Noodles (Pack of 4)", "Nestle", "Instant Food", "280 g", 56.0, 60.0, False, 180),
    ("SKU-TEA-020", "Tata Tea Gold", "Tata Tea", "Tea, Coffee & Health", "250 g", 158.0, 175.0, False, 365),
    ("SKU-COF-021", "Nescafe Classic Instant Coffee", "Nescafe", "Tea, Coffee & Health", "90 g", 340.0, 360.0, False, 365),
    ("SKU-CLN-022", "Surf Excel Easy Wash Detergent", "Surf Excel", "Cleaning Essentials", "1 kg", 132.0, 145.0, False, 730),
    ("SKU-PRS-023", "Dettol Original Bathing Soap (Pack of 4)", "Dettol", "Personal Care", "300 g", 128.0, 140.0, False, 730),
    ("SKU-ELC-024", "Duracell Alkaline AA Batteries (Pack of 4)", "Duracell", "Home & Electronics", "4 pcs", 169.0, 180.0, False, 1825),
]

DELIVERY_PARTNERS = [
    ("Ramesh Yadav", "+91 90011 22001", "Electric Bike"),
    ("Suresh Verma", "+91 90011 22002", "Electric Bike"),
    ("Imran Khan", "+91 90011 22003", "Scooter"),
    ("Deepak Nair", "+91 90011 22004", "Electric Bike"),
    ("Santosh Kumar", "+91 90011 22005", "Bicycle"),
    ("Manoj Tiwari", "+91 90011 22006", "Scooter"),
    ("Akash Pawar", "+91 90011 22007", "Electric Bike"),
    ("Vijay Chauhan", "+91 90011 22008", "Scooter"),
]

PAYMENT_METHODS = ["UPI", "Credit Card", "Debit Card", "Cash on Delivery", "Wallet"]
STATUS_CYCLE = [
    "Order Placed",
    "Preparing",
    "Out for Delivery",
    "Delivered",
    "Cancelled",
    "Refund Processing",
]


def _product_image(sku: str, name: str) -> str:
    label = name.replace(" ", "+")[:22]
    return f"https://placehold.co/240x240/f4fff6/15803d?text={label}"


def seed_products(db) -> list[Product]:
    products = []
    for sku, name, brand, category, unit, price, mrp, is_perishable, expiry_days in DEMO_PRODUCTS:
        existing = db.query(Product).filter(Product.sku == sku).first()
        if existing:
            products.append(existing)
            continue
        p = Product(
            sku=sku,
            name=name,
            brand=brand,
            category=category,
            unit=unit,
            price=price,
            mrp=mrp,
            image_url=_product_image(sku, name),
            is_perishable=is_perishable,
            expiry_days=expiry_days,
        )
        db.add(p)
        db.flush()
        products.append(p)
    db.commit()
    return products


def seed_auth_users() -> tuple[int, int]:
    """Create 20 customer login accounts in supportrag.db (idempotent)."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    created = 0
    skipped = 0
    try:
        for spec in DEMO_CUSTOMERS:
            existing = (
                db.query(User)
                .filter(
                    (func.lower(User.username) == spec["username"].lower())
                    | (func.lower(User.email) == spec["email"].lower())
                )
                .first()
            )
            if existing:
                skipped += 1
                continue
            user = User(
                username=spec["username"],
                email=spec["email"],
                password_hash=hash_password(spec["password"]),
                role="customer",
                is_active=True,
                is_superuser=False,
            )
            db.add(user)
            db.commit()
            created += 1
    finally:
        db.close()
    return created, skipped


def seed_commerce_data() -> dict[str, int]:
    """Seed 20 customers, 24 products, 50 orders, payments, refunds & deliveries."""
    CommerceBase.metadata.create_all(bind=commerce_engine)
    db = CommerceSessionLocal()
    now = _utc_now()
    stats = {"customers_created": 0, "orders_created": 0, "refunds_created": 0}
    try:
        products = seed_products(db)
        order_seq = 90101
        refund_seq = 50101
        payment_seq = 70101

        for idx, spec in enumerate(DEMO_CUSTOMERS):
            cust = (
                db.query(CustomerProfile)
                .filter(CustomerProfile.customer_code == spec["customer_code"])
                .first()
            )
            if not cust:
                cust = CustomerProfile(
                    customer_code=spec["customer_code"],
                    auth_username=spec["username"],
                    full_name=spec["full_name"],
                    email=spec["email"],
                    phone=spec["phone"],
                    address_line=spec["address_line"],
                    city=spec["city"],
                    state=spec["state"],
                    pincode=spec["pincode"],
                    membership_tier=spec["membership_tier"],
                    wallet_balance=spec["wallet_balance"],
                    created_at=now - timedelta(days=90 - idx * 3),
                )
                db.add(cust)
                db.flush()
                stats["customers_created"] += 1

            # Ensure Rahul Sharma (idx 0) has 4 rich orders covering key chatbot test flows;
            # everyone else gets 2–3 diverse orders.
            if idx == 0:
                order_specs = [
                    ("Delivered", "UPI", [0, 1, 2, 10], 1, False),          # Missing/wrong item test (includes Amul Milk 1L!)
                    ("Out for Delivery", "UPI", [5, 6, 7], 0, True),        # Delayed delivery test
                    ("Preparing", "Credit Card", [14, 15, 19], 0, False),   # Cancellation eligible test
                    ("Refund Processing", "UPI", [3, 4, 13], 3, False),     # Refund status tracking test
                ]
            else:
                s1 = STATUS_CYCLE[idx % len(STATUS_CYCLE)]
                s2 = "Delivered" if s1 != "Delivered" else "Preparing"
                p1 = PAYMENT_METHODS[idx % len(PAYMENT_METHODS)]
                p2 = PAYMENT_METHODS[(idx + 2) % len(PAYMENT_METHODS)]
                base_i = (idx * 3) % len(products)
                items1 = [base_i, (base_i + 1) % len(products), (base_i + 4) % len(products)]
                items2 = [(base_i + 2) % len(products), (base_i + 6) % len(products)]
                order_specs = [
                    (s1, p1, items1, idx % 2, s1 == "Out for Delivery" and idx % 3 == 0),
                    (s2, p2, items2, 4 + (idx % 10), False),
                ]

            for o_idx, (status, pay_method, item_indices, days_ago, is_delayed) in enumerate(order_specs):
                order_code = f"BLK-ORD-{order_seq}"
                order_seq += 1

                existing_order = db.query(Order).filter(Order.order_code == order_code).first()
                if existing_order:
                    continue

                selected_products = [products[i] for i in item_indices]
                subtotal = round(sum(p.price for p in selected_products), 2)
                delivery_fee = 0.0 if (cust.membership_tier == "Gold" or subtotal >= 199) else 25.0
                discount = 20.0 if subtotal >= 250 else 0.0
                total_amount = round(subtotal + delivery_fee - discount, 2)

                placed_at = now - timedelta(days=days_ago, hours=(o_idx * 2 + idx % 5))
                eta_at = placed_at + timedelta(minutes=12 if not is_delayed else 38)
                delivered_at = (
                    placed_at + timedelta(minutes=14)
                    if status in ("Delivered", "Refund Processing")
                    else None
                )
                cancelled_at = placed_at + timedelta(minutes=4) if status == "Cancelled" else None
                cancel_reason = "Customer requested cancellation before dispatch." if status == "Cancelled" else None

                if status == "Refund Processing":
                    pay_status = "Refunded"
                elif status == "Cancelled" and pay_method != "Cash on Delivery":
                    pay_status = "Refunded"
                elif pay_method == "Cash on Delivery" and status != "Delivered":
                    pay_status = "Pending"
                else:
                    pay_status = "Paid"

                order = Order(
                    order_code=order_code,
                    customer_id=cust.id,
                    status=status,
                    payment_method=pay_method,
                    payment_status=pay_status,
                    subtotal=subtotal,
                    delivery_fee=delivery_fee,
                    discount_amount=discount,
                    total_amount=total_amount,
                    delivery_address=f"{cust.address_line}, {cust.city}, {cust.state} - {cust.pincode}",
                    placed_at=placed_at,
                    estimated_delivery_at=eta_at,
                    delivered_at=delivered_at,
                    cancelled_at=cancelled_at,
                    cancellation_reason=cancel_reason,
                    is_delayed=is_delayed,
                )
                db.add(order)
                db.flush()
                stats["orders_created"] += 1

                for p in selected_products:
                    qty = 1
                    item = OrderItem(
                        order_id=order.id,
                        product_id=p.id,
                        product_name=p.name,
                        unit=p.unit,
                        quantity=qty,
                        unit_price=p.price,
                        total_price=round(p.price * qty, 2),
                        image_url=p.image_url,
                    )
                    db.add(item)

                # Payment record
                pay_code = f"BLK-PAY-{payment_seq}"
                payment_seq += 1
                payment = Payment(
                    payment_code=pay_code,
                    order_id=order.id,
                    customer_id=cust.id,
                    method=pay_method,
                    amount=total_amount,
                    status="Refunded" if pay_status == "Refunded" else ("Pending" if pay_status == "Pending" else "Success"),
                    transaction_ref=f"TXN{payment_seq}{idx:02d}{o_idx}",
                    paid_at=placed_at,
                )
                db.add(payment)

                # Refund record for Refund Processing or prepaid Cancelled orders
                if status == "Refund Processing" or (status == "Cancelled" and pay_method != "Cash on Delivery"):
                    ref_code = f"BLK-REF-{refund_seq}"
                    refund_seq += 1
                    refund = Refund(
                        refund_code=ref_code,
                        order_id=order.id,
                        customer_id=cust.id,
                        payment_method=pay_method,
                        amount=total_amount,
                        reason="Missing or damaged item reported by customer."
                        if status == "Refund Processing"
                        else "Order cancelled before dispatch.",
                        status="Processing" if status == "Refund Processing" else "Initiated",
                        estimated_completion_at=now + timedelta(days=3 if pay_method != "Wallet" else 0, hours=4),
                        created_at=placed_at + timedelta(hours=1),
                        updated_at=now - timedelta(hours=2),
                    )
                    db.add(refund)
                    stats["refunds_created"] += 1

                # Delivery info record
                partner_name, partner_phone, vehicle = DELIVERY_PARTNERS[(idx + o_idx) % len(DELIVERY_PARTNERS)]
                note_map = {
                    "Order Placed": "Order received at dark store; awaiting packer assignment.",
                    "Preparing": "Store staff is packing your items carefully.",
                    "Out for Delivery": (
                        "Delayed due to heavy traffic near your area. Partner is on the way."
                        if is_delayed
                        else "Delivery partner has picked up your order and is heading to you."
                    ),
                    "Delivered": "Delivered at doorstep and marked completed.",
                    "Cancelled": "Delivery cancelled before dispatch.",
                    "Refund Processing": "Original order delivered; refund request is under processing.",
                }
                delivery = DeliveryInfo(
                    order_id=order.id,
                    partner_name=partner_name,
                    partner_phone=partner_phone,
                    vehicle_type=vehicle,
                    dark_store_name=f"AssistIQ QuickMart - {cust.city} Central",
                    eta_minutes=28 if is_delayed else (8 if status == "Out for Delivery" else (12 if status in ("Order Placed", "Preparing") else 0)),
                    current_status_note=note_map[status],
                    delay_reason="Traffic congestion / peak hour rush" if is_delayed else None,
                    proof_of_delivery_note="Handed over at reception" if status == "Delivered" else None,
                    updated_at=now - timedelta(minutes=5 if status in ("Order Placed", "Preparing", "Out for Delivery") else 180),
                )
                db.add(delivery)

            db.commit()
    finally:
        db.close()
    return stats


def main() -> None:
    print("Seeding 20 demo customer login accounts into supportrag.db...")
    users_created, users_skipped = seed_auth_users()
    print(f"  Auth DB: created={users_created}, skipped={users_skipped}")

    print("Seeding separate commerce database into commerce_demo.db...")
    stats = seed_commerce_data()
    print(
        f"  Commerce DB: customers_created={stats['customers_created']}, "
        f"orders_created={stats['orders_created']}, refunds_created={stats['refunds_created']}"
    )
    print("Done!")


if __name__ == "__main__":
    main()
