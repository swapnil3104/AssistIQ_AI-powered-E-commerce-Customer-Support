from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.core.config import settings


# ---------------------------------------------------------------------------
# Base class for SQLAlchemy models
# ---------------------------------------------------------------------------
class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""
    pass


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
_engine_kwargs = {
    "pool_pre_ping": True,
    "echo": settings.debug,  # SQL logging in debug mode
}
if settings.database_url.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.database_url, **_engine_kwargs)


# ---------------------------------------------------------------------------
# Session local
# ---------------------------------------------------------------------------
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def ensure_order_code_columns() -> None:
    """Safely add nullable order_code columns on existing SQLite dev databases."""
    from sqlalchemy import inspect, text

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        if "conversations" in tables:
            cols = {c["name"] for c in inspector.get_columns("conversations")}
            if "order_code" not in cols:
                conn.execute(text("ALTER TABLE conversations ADD COLUMN order_code VARCHAR(40)"))
        if "tickets" in tables:
            cols = {c["name"] for c in inspector.get_columns("tickets")}
            if "order_code" not in cols:
                conn.execute(text("ALTER TABLE tickets ADD COLUMN order_code VARCHAR(40)"))


# ---------------------------------------------------------------------------
# Dependency: get_db
# ---------------------------------------------------------------------------
def get_db():
    """Yield a SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()