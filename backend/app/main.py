"""
FastAPI application factory for the ACL Vector Database.

Responsibilities:
  - CORS middleware locked to a single allowed origin
  - SlowAPI rate limiting (applied globally; per-route limits in routers)
  - Global exception handler that never leaks stack traces or vector data
  - Health-check endpoint
  - Startup hook that ensures a default admin user exists
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from passlib.context import CryptContext
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import select

from app.config import settings
from app.database import async_session_factory
from app.models import Role, User, UserRole
from app.schemas import ErrorResponse

# ── Logging ─────────────────────────────────────────────────────────
logger = logging.getLogger("acl_vector_db")

# ── Password Hashing ───────────────────────────────────────────────
# bcrypt is the only allowed scheme; "auto" marks deprecated hashes
# for transparent re-hashing on next login.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# ── Rate Limiter ────────────────────────────────────────────────────
# Imported from a shared module to avoid circular imports between
# main.py and route modules that need the @limiter.limit() decorator.
from app.rate_limit import limiter

# ── Startup Logic ──────────────────────────────────────────────────

async def _ensure_admin_user() -> None:
    """Create a default admin user and role if they don't already exist.

    The default password ("admin123") MUST be changed immediately in
    production — it exists solely to bootstrap the system.
    """
    async with async_session_factory() as session:
        async with session.begin():
            result = await session.execute(
                select(Role).where(Role.name == "admin")
            )
            admin_role = result.scalar_one_or_none()

            if admin_role is None:
                admin_role = Role(name="admin", description="Full system administrator")
                session.add(admin_role)
                await session.flush()
                logger.info("Created default 'admin' role (id=%s).", admin_role.id)

            result = await session.execute(
                select(User).where(User.username == "admin")
            )
            admin_user = result.scalar_one_or_none()

            if admin_user is None:
                admin_user = User(
                    username="admin",
                    password_hash=pwd_context.hash("admin123"),
                    is_active=True,
                )
                session.add(admin_user)
                await session.flush()
                logger.info("Created default 'admin' user (id=%s).", admin_user.id)

                session.add(UserRole(user_id=admin_user.id, role_id=admin_role.id))
                logger.info("Assigned 'admin' role to 'admin' user.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — runs startup/shutdown logic."""
    await _ensure_admin_user()
    yield


# ── Application ─────────────────────────────────────────────────────
app = FastAPI(
    title="ACL Vector Database",
    description="Secure, role-based vector similarity search backed by pgvector.",
    version="0.1.0",
    lifespan=lifespan,
)

# Attach the limiter to app state so SlowAPIMiddleware can find it.
app.state.limiter = limiter

# ── Middleware ──────────────────────────────────────────────────────

# SlowAPI rate-limiting middleware (must be added before CORS so that
# rate-limit headers appear on pre-flight responses too).
app.add_middleware(SlowAPIMiddleware)

# CORS — only the configured frontend origin is permitted.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.cors_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Exception Handlers ─────────────────────────────────────────────

# SlowAPI's built-in handler returns a proper 429 with Retry-After.
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler that returns a safe ErrorResponse.

    Security rules:
      - NEVER include Python tracebacks in the response body.
      - NEVER echo back vector / embedding data.
      - Authentication failures get a generic "Invalid credentials" message
        to prevent user-enumeration attacks.
    """
    # Log the full exception server-side for debugging.
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)

    # Determine a safe status code and message.
    status_code = getattr(exc, "status_code", 500)

    # Auth-related errors → generic message.
    if status_code in (401, 403):
        body = ErrorResponse(
            error_code="AUTH_ERROR",
            message="Invalid credentials",
        )
    else:
        body = ErrorResponse(
            error_code="INTERNAL_ERROR",
            message="An unexpected error occurred. Please try again later.",
        )

    return JSONResponse(status_code=status_code, content=body.model_dump())


# ── Health Check ────────────────────────────────────────────────────

@app.get("/health", tags=["monitoring"])
async def health_check() -> dict[str, str]:
    """Lightweight liveness probe for container orchestrators."""
    return {"status": "ok"}


# ── Router Includes ────────────────────────────────────────────────
from app.auth.routes import router as auth_router
from app.admin.routes import router as admin_router
from app.search.routes import router as search_router
from app.data.routes import router as data_router

app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(admin_router, prefix="/admin", tags=["admin"])
app.include_router(search_router, tags=["search"])
app.include_router(data_router, prefix="/data", tags=["data"])


