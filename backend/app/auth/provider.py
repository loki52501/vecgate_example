"""
Pluggable authentication provider protocol and local JWT implementation.

The ``AuthProvider`` protocol defines the interface that any auth backend
must satisfy.  The default ``LocalJWTProvider`` signs and verifies tokens
using an HS256 shared secret — suitable for single-service deployments.

To swap in an external identity provider (Auth0, Keycloak, etc.), simply
implement ``AuthProvider`` and reassign the module-level ``auth_provider``.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Protocol

import jwt  # PyJWT — https://pyjwt.readthedocs.io/
from passlib.context import CryptContext

from app.config import settings

# ── Password Hashing ──────────────────────────────────────────────────
# bcrypt is the only allowed scheme.  ``deprecated="auto"`` tells passlib
# to transparently re-hash passwords that use older / weaker schemes on
# the next successful login.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthProvider(Protocol):
    """Protocol for swappable auth providers.

    Any object that implements ``create_token`` and ``verify_token`` with
    the correct signatures can be used as an ``AuthProvider`` — no
    inheritance required (structural subtyping).
    """

    def create_token(self, user_id: int, roles: list[int]) -> str:
        """Produce an opaque bearer token encoding the user's identity."""
        ...

    def verify_token(self, token: str) -> dict:
        """Validate a bearer token and return its decoded payload.

        Must raise on expiry, tampering, or invalid structure.
        """
        ...


class LocalJWTProvider:
    """Local JWT provider using HS256 shared secret.

    Tokens carry:
      - ``sub``   — the user ID (as a string, per JWT convention)
      - ``roles`` — list of role IDs the user held at login time
      - ``exp``   — UTC expiry timestamp
      - ``iat``   — UTC issued-at timestamp
    """

    def create_token(self, user_id: int, roles: list[int]) -> str:
        """Sign and return a JWT containing user identity and role IDs."""
        now = datetime.now(timezone.utc)
        expire = now + timedelta(minutes=settings.jwt_expire_minutes)
        payload = {
            "sub": str(user_id),
            "roles": roles,
            "exp": expire,
            "iat": now,
        }
        return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)

    def verify_token(self, token: str) -> dict:
        """Decode and verify a JWT, raising on any validation failure.

        PyJWT automatically checks ``exp`` and rejects expired tokens.
        """
        return jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )


# ── Module-level singleton ────────────────────────────────────────────
# Import this wherever you need to create or verify tokens.  Replace it
# at module level (or via dependency injection) to swap providers.
auth_provider: AuthProvider = LocalJWTProvider()
