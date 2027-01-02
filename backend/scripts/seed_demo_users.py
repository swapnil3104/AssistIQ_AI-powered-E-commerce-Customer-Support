"""Seed idempotent demo user accounts for local development and testing.

Usage (from backend/):
    python scripts/seed_demo_users.py

Note: These credentials are for local development and demos only.
Do NOT run this script in production.
"""

from pathlib import Path
import sys

# Ensure backend/ is importable when executed directly
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func

from app.core.db import Base, SessionLocal, engine
from app.core.security import hash_password
from app.models import User


DEMO_USERS = [
    {
        "username": "admin",
        "email": "admin@assistiq.local",
        "password": "AdminDemo123!",
        "role": "admin",
        "is_superuser": True,
    },
    {
        "username": "agent",
        "email": "agent@assistiq.local",
        "password": "AgentDemo123!",
        "role": "agent",
        "is_superuser": False,
    },
    {
        "username": "customer",
        "email": "customer@assistiq.local",
        "password": "CustomerDemo123!",
        "role": "customer",
        "is_superuser": False,
    },
]


def seed_demo_users() -> None:
    """Create missing demo users without overwriting existing accounts."""
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        for spec in DEMO_USERS:
            existing = (
                db.query(User)
                .filter(
                    (func.lower(User.username) == spec["username"].lower())
                    | (func.lower(User.email) == spec["email"].lower())
                )
                .first()
            )
            if existing:
                print(f"[SKIP] {spec['role']} account '{spec['username']}' already exists.")
                continue

            user = User(
                username=spec["username"],
                email=spec["email"],
                password_hash=hash_password(spec["password"]),
                role=spec["role"],
                is_active=True,
                is_superuser=spec["is_superuser"],
            )
            db.add(user)
            db.commit()
            print(f"[CREATED] {spec['role']} account '{spec['username']}' ({spec['email']}).")
    finally:
        db.close()


if __name__ == "__main__":
    seed_demo_users()
