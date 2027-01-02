"""Separate database configuration for demo e-commerce customer & order data.

This database is intentionally isolated from AssistIQ's core support database
(supportrag.db) which stores auth users, conversations, messages, tickets,
documents, audit logs, and evaluation runs.

Configure via COMMERCE_DATABASE_URL env var. Defaults to:
    sqlite:///<backend_dir>/commerce_demo.db
"""

import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_DEFAULT_SQLITE_PATH = _BACKEND_DIR / "commerce_demo.db"

COMMERCE_DATABASE_URL = os.getenv(
    "COMMERCE_DATABASE_URL",
    f"sqlite:///{_DEFAULT_SQLITE_PATH.as_posix()}",
)


class CommerceBase(DeclarativeBase):
    """Base class for all separate commerce database models."""
    pass


_engine_kwargs = {
    "pool_pre_ping": True,
}
if COMMERCE_DATABASE_URL.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}

commerce_engine = create_engine(COMMERCE_DATABASE_URL, **_engine_kwargs)

CommerceSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=commerce_engine,
)


def get_commerce_db():
    """Yield a SQLAlchemy session for the separate commerce database."""
    db = CommerceSessionLocal()
    try:
        yield db
    finally:
        db.close()
