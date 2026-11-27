"""Yumgo — FastAPI application entrypoint."""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import settings
from app.core.logging_config import configure_logging
from app.core.middleware import RequestContextMiddleware, SecurityHeadersMiddleware
from app.core.realtime import manager
from app.database import Base, SessionLocal, engine
from app.models import (  # noqa: F401  (imported so the tables are registered)
    AuditLog,
    ChatMessage,
    Escrow,
    EscrowInvite,
    EscrowMember,
    EscrowStatusHistory,
    EscrowTransaction,
    Notification,
    PlatformWallet,
    RefreshToken,
    User,
)
from app.routers import admin, auth, chat, escrows, invites, notifications, ws
from app.services import auth as auth_service
from app.services import escrows as escrow_service
from app.services import payments as payment_service
from app.services.errors import EscrowError

configure_logging(settings.log_level, settings.log_json)
logger = logging.getLogger("yumgo.app")

#: How often to look for escrows whose expiration period has elapsed.
EXPIRY_SWEEP_SECONDS = 60
#: Expired refresh tokens are only cleaned up hourly; they are already unusable.
TOKEN_PURGE_SECONDS = 3600


async def _background_loop(interval: int, work, description: str) -> None:
    """Run `work` in a threadpool every `interval` seconds, forever."""
    while True:
        try:
            await asyncio.sleep(interval)
            result = await asyncio.to_thread(work)
            if result:
                logger.info("%s: %s", description, result)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - a bad pass must not kill the loop
            logger.exception("%s failed", description)


def _sweep_expiries() -> int:
    db = SessionLocal()
    try:
        return escrow_service.expire_due_escrows(db)
    finally:
        db.close()


def _purge_tokens() -> int:
    db = SessionLocal()
    try:
        return auth_service.purge_expired(db)
    finally:
        db.close()


def _bootstrap() -> None:
    """Bring the platform's own accounts and settings up to date on boot."""
    db = SessionLocal()
    try:
        payment_service.ensure_wallets(db)
        # Creates the Escrow Admin account, and repairs it if an older build
        # left it without staff access or with a stale password.
        admin = escrow_service.ensure_admin_user(db)
        logger.info(
            "Escrow admin ready: %s (staff=%s)", admin.display_username, admin.is_staff
        )
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Small single-file SQLite app: create tables on boot rather than pulling
    # in a migration tool for first run. Alembic owns schema changes after
    # that — see `alembic/` and the deployment guide.
    Base.metadata.create_all(bind=engine)
    _bootstrap()

    manager.bind_loop(asyncio.get_running_loop())

    tasks = [
        asyncio.create_task(_background_loop(EXPIRY_SWEEP_SECONDS, _sweep_expiries, "Expired escrows")),
        asyncio.create_task(
            _background_loop(TOKEN_PURGE_SECONDS, _purge_tokens, "Purged refresh tokens")
        ),
    ]
    logger.info("Yumgo API started (env=%s)", settings.app_env)
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError):
                await task


DESCRIPTION = """
Yumgo is a manual crypto escrow platform. Buyers deposit the full amount to a
platform address, an administrator confirms the deposit by hand, and the buyer
then releases the funds to the seller in two halves.

**This build performs no on-chain operations.** Wallet addresses are
placeholders configured by staff, and every payment is a record created by a
person and verified by an administrator.

### Authentication

Send `Authorization: Bearer <access_token>`. Access tokens are short-lived;
call `POST /api/auth/refresh` to rotate the session using the HttpOnly refresh
cookie (which requires the CSRF header).
"""

TAGS = [
    {"name": "auth", "description": "Registration, login, session refresh."},
    {"name": "escrows", "description": "Create escrows, list them, run lifecycle actions."},
    {"name": "invites", "description": "Seller invitation links."},
    {"name": "chat", "description": "Escrow chat history, attachments, read receipts."},
    {"name": "notifications", "description": "In-app notification feed."},
    {"name": "admin", "description": "Staff-only. Payments, users, moderation, audit."},
    {"name": "health", "description": "Liveness and readiness probes."},
]

app = FastAPI(
    title=f"{settings.app_name} API",
    description=DESCRIPTION,
    version="2.0.0",
    lifespan=lifespan,
    openapi_tags=TAGS,
    # Swagger is a development convenience by default. Turning it on in
    # production is a deliberate act, because it enumerates every endpoint.
    docs_url="/api/docs" if settings.enable_docs else None,
    openapi_url="/api/openapi.json" if settings.enable_docs else None,
    redoc_url="/api/redoc" if settings.enable_docs else None,
    contact={"name": "Yumgo Support", "email": settings.escrow_admin_email},
    license_info={"name": "Proprietary"},
)

# Order matters: the outermost middleware is added last, so security headers
# wrap everything and the request id is available to the logger inside.
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", settings.csrf_header_name, "X-Request-ID"],
    expose_headers=["X-Request-ID", "X-RateLimit-Limit", "X-RateLimit-Remaining"],
    max_age=600,
)


def _error(request: Request, status_code: int, detail: str) -> JSONResponse:
    """Uniform error shape. The frontend renders `detail` verbatim."""
    return JSONResponse(
        status_code=status_code,
        content={"detail": detail, "request_id": getattr(request.state, "request_id", None)},
    )


@app.exception_handler(EscrowError)
async def escrow_error_handler(request: Request, exc: EscrowError) -> JSONResponse:
    """Domain errors carry their own status code and a user-safe message."""
    return _error(request, exc.status_code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Flatten Pydantic's error list into a single readable message."""
    errors = exc.errors()
    if errors:
        first = errors[0]
        field = str(first["loc"][-1]).replace("_", " ") if first.get("loc") else "input"
        message = first.get("msg", "Invalid input.")
        message = message.removeprefix("Value error, ")
        detail = (
            message
            if message.lower().startswith(field.lower())
            else f"{field.capitalize()}: {message}"
        )
    else:
        detail = "Invalid input."
    return _error(request, 422, detail)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
    response = _error(request, exc.status_code, detail)
    for key, value in (exc.headers or {}).items():
        response.headers[key] = value
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Never leak a stack trace to a client.

    The traceback goes to the log with the request id; the caller gets that id
    and nothing else, so a support conversation can still find the failure.
    """
    request_id = getattr(request.state, "request_id", None)
    logger.exception(
        "Unhandled error", extra={"request_id": request_id, "path": request.url.path}
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Something went wrong on our side. Please try again, and quote "
            "the reference below if it keeps happening.",
            "request_id": request_id,
        },
    )


app.include_router(auth.router)
app.include_router(escrows.router)
app.include_router(invites.router)
app.include_router(chat.router)
app.include_router(notifications.router)
app.include_router(admin.router)
app.include_router(ws.router)


@app.get("/api/health", tags=["health"], summary="Liveness probe")
def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env}


@app.get("/api/health/ready", tags=["health"], summary="Readiness probe")
def readiness():
    """Checks the database is actually reachable, not just that we are up."""
    from sqlalchemy import text

    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready"}
    except Exception:  # noqa: BLE001
        logger.exception("Readiness check failed")
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    finally:
        db.close()
