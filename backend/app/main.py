import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import setup_logging

# Initialize logging with request ID support
logger = setup_logging()


async def _watch_policies_loop(stop_event: asyncio.Event) -> None:
    """Periodically check backend/policies/ and auto-sync changes into the DB."""
    from app.services.policy_sync import sync_policies_to_db

    interval = max(0.5, float(settings.policy_sync_interval_seconds))
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
            break
        except asyncio.TimeoutError:
            try:
                await asyncio.to_thread(sync_policies_to_db, None, False)
            except Exception as exc:
                logger.warning("Policy auto-sync failed: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Manage application startup and shutdown lifecycle."""
    from app.core.db import ensure_order_code_columns
    from app.services.policy_sync import sync_policies_to_db

    try:
        ensure_order_code_columns()
    except Exception as exc:
        logger.warning("Could not verify order_code columns on startup: %s", exc)

    try:
        summary = sync_policies_to_db(force=True)
        logger.info("Initial policy sync complete: %s", summary, extra={"request_id": "startup"})
    except Exception as exc:
        logger.warning("Initial policy sync failed: %s", exc)

    stop_event = asyncio.Event()
    watcher_task = asyncio.create_task(_watch_policies_loop(stop_event))
    logger.info("SupportRAG AI Backend starting up", extra={"request_id": "startup"})
    try:
        yield
    finally:
        stop_event.set()
        try:
            await watcher_task
        except asyncio.CancelledError:
            pass
        logger.info("SupportRAG AI Backend shutting down", extra={"request_id": "shutdown"})


# Create the main app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-powered E-commerce Customer Support Platform",
    debug=settings.debug,
    lifespan=lifespan,
)

# Add CORS middleware with explicit allowed methods and headers
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.backend_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach standard defensive HTTP security headers to all responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["X-XSS-Protection"] = "0"
    if not settings.debug:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Prevent stack trace leakage in production while logging errors server-side."""
    logger.exception(
        "Unhandled exception processing %s %s",
        request.method,
        request.url.path,
        extra={"request_id": request.headers.get("X-Request-ID", "n/a")},
    )
    detail = str(exc) if settings.debug else "Internal server error"
    response = JSONResponse(status_code=500, content={"detail": detail})
    origin = request.headers.get("origin")
    if origin and origin in settings.backend_cors_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Vary"] = "Origin"
    return response

# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
from app.api.admin_dashboard import router as admin_dashboard_router
from app.api.routes_auth import router as auth_router
from app.api.routes_chat import router as chat_router
from app.api.routes_commerce import router as commerce_router
from app.api.routes_evaluation import router as evaluation_router
from app.api.routes_health import router as health_router
from app.api.routes_tickets import router as tickets_router

app.include_router(admin_dashboard_router)
app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(commerce_router)
app.include_router(evaluation_router)
app.include_router(health_router)
app.include_router(tickets_router)