"""
FastAPI dependencies for authentication and authorisation.

Three layers of protection, each building on the previous one:

  1. ``get_current_user``     — verifies the JWT and extracts user_id.
  2. ``get_user_permissions`` — resolves the user's roles and facets
                                from the database (never from the JWT
                                cache) so revoked permissions take
                                effect immediately.
  3. ``require_admin``        — rejects non-admin callers with 403.

Usage in route handlers::

    @router.get("/protected")
    async def protected(ctx: UserContext = Depends(get_user_permissions)):
        ...
"""

from __future__ import annotations

from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.provider import auth_provider
from app.database import get_db
from app.models import Facet, Role, RoleFacet, UserRole

# ── OAuth2 scheme ─────────────────────────────────────────────────────
# ``tokenUrl`` tells Swagger UI where to obtain a token; it does not
# affect runtime behaviour.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


# ── UserContext ───────────────────────────────────────────────────────
@dataclass
class UserContext:
    """Immutable bag of identity + permission data for the current user.

    Constructed fresh on every request by ``get_user_permissions`` so
    that role / facet changes are reflected immediately.
    """

    user_id: int
    role_names: list[str] = field(default_factory=list)
    facet_ids: list[int] = field(default_factory=list)


# ── Dependency 1: JWT verification ───────────────────────────────────
async def get_current_user(
    token: str = Depends(oauth2_scheme),
) -> int:
    """Decode the bearer JWT and return the ``user_id`` (int).

    Raises ``401 Unauthorized`` on any JWT failure (expired, tampered,
    malformed).  The error message is deliberately generic to avoid
    leaking information about *why* the token was rejected.
    """
    try:
        payload = auth_provider.verify_token(token)
        user_id = int(payload["sub"])
    except Exception:
        # Generic message — never reveal whether the token was expired,
        # tampered with, or simply missing the ``sub`` claim.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_id


# ── Dependency 2: DB-resolved permissions ────────────────────────────
async def get_user_permissions(
    user_id: int = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserContext:
    """Query the database for the user's roles and authorised facet IDs.

    ALWAYS resolves from the database — never from JWT claims — so that
    permission changes (role grants / revocations, facet reassignment)
    take effect without waiting for the token to expire.

    Returns a ``UserContext`` dataclass that downstream dependencies and
    route handlers can inspect.
    """
    # ── Fetch role names via user_roles → roles ──────────────────────
    role_result = await db.execute(
        select(Role.name, Role.id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user_id)
    )
    role_rows = role_result.all()
    role_names = [row[0] for row in role_rows]
    role_ids = [row[1] for row in role_rows]

    # ── Fetch authorised facet IDs via role_facets ───────────────────
    facet_ids: list[int] = []
    if role_ids:
        facet_result = await db.execute(
            select(RoleFacet.facet_id)
            .where(RoleFacet.role_id.in_(role_ids))
            .distinct()
        )
        facet_ids = [row[0] for row in facet_result.all()]

    return UserContext(
        user_id=user_id,
        role_names=role_names,
        facet_ids=facet_ids,
    )


# ── Dependency 3: Admin gate ─────────────────────────────────────────
async def require_admin(
    user_context: UserContext = Depends(get_user_permissions),
) -> UserContext:
    """Raise ``403 Forbidden`` if the user does not hold the 'admin' role.

    Use this as a dependency on admin-only routes::

        @router.delete("/users/{id}", dependencies=[Depends(require_admin)])
    """
    if "admin" not in user_context.role_names:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return user_context
