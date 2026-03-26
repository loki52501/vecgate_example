"""
Tests for the authentication system (login, /me, token refresh).

Each test exercises one specific behaviour of the /auth endpoints.
All tests run against an in-memory SQLite database seeded by the
fixtures in ``conftest.py``.
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


# ══════════════════════════════════════════════════════════════════════
# Login
# ══════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_login_valid_credentials(client: AsyncClient):
    """Correct admin credentials should return a bearer token."""
    resp = await client.post(
        "/auth/login", json={"username": "admin", "password": "admin123"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_invalid_credentials(client: AsyncClient):
    """Wrong password should return 401 Unauthorized."""
    resp = await client.post(
        "/auth/login", json={"username": "admin", "password": "wrong"}
    )
    assert resp.status_code == 401


# ══════════════════════════════════════════════════════════════════════
# GET /auth/me
# ══════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_me_endpoint(client: AsyncClient, admin_token: str):
    """Authenticated admin should see their profile and facets list."""
    resp = await client.get(
        "/auth/me", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "admin"
    assert "facets" in data


@pytest.mark.asyncio
async def test_me_no_token(client: AsyncClient):
    """Missing Authorization header should return 401."""
    resp = await client.get("/auth/me")
    assert resp.status_code == 401


# ══════════════════════════════════════════════════════════════════════
# POST /auth/refresh
# ══════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_refresh_token(client: AsyncClient, admin_token: str):
    """Valid JWT should be refreshable for a new token."""
    resp = await client.post(
        "/auth/refresh", headers={"Authorization": f"Bearer {admin_token}"}
    )
    assert resp.status_code == 200
    assert "access_token" in resp.json()


# ══════════════════════════════════════════════════════════════════════
# Expired token
# ══════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_expired_token_rejected(client: AsyncClient):
    """An expired JWT should be rejected with 401."""
    import jwt as pyjwt
    from datetime import datetime, timedelta, timezone

    # Forge a token that expired 1 minute ago using the test secret.
    expired_token = pyjwt.encode(
        {
            "sub": "1",
            "roles": [1],
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1),
        },
        "test_jwt_secret",
        algorithm="HS256",
    )
    resp = await client.get(
        "/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert resp.status_code == 401
