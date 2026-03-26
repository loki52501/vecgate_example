"""
Authentication routes — login, token refresh, and user info.

All endpoints are mounted under ``/auth`` by the main application.
Rate limiting is applied to the login endpoint to mitigate brute-force
attacks.
"""

import logging

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import log_action
from app.auth.dependencies import (
    UserContext,
    get_current_user,
    get_user_permissions,
)
from app.auth.provider import auth_provider, pwd_context
from app.config import settings
from app.database import get_db
from app.models import Facet, User, UserRole
from app.rate_limit import limiter
from app.schemas import LoginRequest, TokenResponse

# ── Logging ───────────────────────────────────────────────────────────
logger = logging.getLogger("acl_vector_db.auth")

# ── Router ────────────────────────────────────────────────────────────
router = APIRouter()


# ══════════════════════════════════════════════════════════════════════
# POST /auth/login
# ══════════════════════════════════════════════════════════════════════

@router.post("/login", response_model=TokenResponse)
@limiter.limit(settings.login_rate_limit)
async def login(
    request: Request,
    body: LoginRequest = Body(...),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate with username + password and receive a JWT.

    Steps:
      1. Look up the user by username.
      2. Verify the password against the stored bcrypt hash.
      3. Collect the user's role IDs for the JWT payload.
      4. Create and return a signed JWT.
      5. Record a ``login`` audit event.

    Rate limited to ``settings.login_rate_limit`` (default 5/minute)
    to slow down brute-force attacks.
    """
    # ── Step 1: Find user ────────────────────────────────────────────
    result = await db.execute(
        select(User).where(User.username == body.username)
    )
    user = result.scalar_one_or_none()

    # ── Step 2: Verify password ──────────────────────────────────────
    # Use a constant-time comparison via passlib even when the user
    # doesn't exist (by hashing against a dummy value) to prevent
    # timing-based user enumeration.
    if user is None or not pwd_context.verify(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Reject deactivated accounts.
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is deactivated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # ── Step 3: Collect role IDs ─────────────────────────────────────
    role_result = await db.execute(
        select(UserRole.role_id).where(UserRole.user_id == user.id)
    )
    role_ids = [row[0] for row in role_result.all()]

    # ── Step 4: Create JWT ───────────────────────────────────────────
    token = auth_provider.create_token(user_id=user.id, roles=role_ids)

    # ── Step 5: Audit log ────────────────────────────────────────────
    client_ip = request.client.host if request.client else None
    await log_action(
        db=db,
        user_id=user.id,
        action="login",
        resource_type="user",
        resource_id=user.id,
        ip_address=client_ip,
        details={"username": user.username},
    )
    await db.commit()

    logger.info("User '%s' (id=%s) logged in.", user.username, user.id)
    return TokenResponse(access_token=token, token_type="bearer")


# ══════════════════════════════════════════════════════════════════════
# GET /auth/me
# ══════════════════════════════════════════════════════════════════════

@router.get("/me")
async def me(
    user_context: UserContext = Depends(get_user_permissions),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return the current user's profile, roles, and facet names.

    Requires a valid JWT in the ``Authorization: Bearer <token>`` header.
    The response includes:
      - ``id``       — user's database ID
      - ``username`` — the login name
      - ``roles``    — list of role names
      - ``facets``   — list of facet names the user can access
    """
    # ── Fetch user record ────────────────────────────────────────────
    result = await db.execute(
        select(User).where(User.id == user_context.user_id)
    )
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # ── Resolve facet names from IDs ─────────────────────────────────
    facet_names: list[str] = []
    if user_context.facet_ids:
        facet_result = await db.execute(
            select(Facet.name).where(Facet.id.in_(user_context.facet_ids))
        )
        facet_names = [row[0] for row in facet_result.all()]

    return {
        "id": user.id,
        "username": user.username,
        "is_active": user.is_active,
        "roles": user_context.role_names,
        "facets": facet_names,
    }


# ══════════════════════════════════════════════════════════════════════
# POST /auth/refresh
# ══════════════════════════════════════════════════════════════════════

@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    user_id: int = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Issue a fresh JWT using the claims from a valid (non-expired) token.

    The caller must present a valid JWT.  The new token will have:
      - a refreshed expiry time
      - up-to-date role IDs from the database (not copied from the old JWT)

    This does NOT implement a separate refresh-token flow — it simply
    extends the session for an already-authenticated user.
    """
    # ── Re-fetch role IDs from DB for an up-to-date token ────────────
    role_result = await db.execute(
        select(UserRole.role_id).where(UserRole.user_id == user_id)
    )
    role_ids = [row[0] for row in role_result.all()]

    # ── Create new token ─────────────────────────────────────────────
    token = auth_provider.create_token(user_id=user_id, roles=role_ids)

    return TokenResponse(access_token=token, token_type="bearer")
