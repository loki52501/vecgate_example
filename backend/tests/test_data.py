"""Tests for the data insert endpoints.

Since tests use SQLite (no pgvector), the Vector column is compiled as
TEXT (see conftest.py).  Inserts store the embedding as a string
representation, which is acceptable for testing ACL enforcement and
API-level validation.

Facet IDs are discovered dynamically via the /auth/me endpoint to avoid
hardcoding values that depend on autoincrement ordering.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select

from app.config import settings
from app.models import Facet, RoleFacet, Role


# ── Helper: build a dummy embedding of the correct dimension ─────────

def _dummy_embedding() -> list[float]:
    """Return a zero-vector of the configured dimension."""
    return [0.0] * settings.vector_dimension


async def _get_authorized_facet_id(client, token: str) -> int:
    """Query /auth/me to find a facet the user is authorised for.

    Uses the live API to discover which facets the user currently has,
    avoiding hardcoded IDs that break when prior tests modify permissions.
    """
    from tests.conftest import TestSessionFactory

    # Use the /auth/me endpoint to get the user's current facets.
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    me = resp.json()
    facet_names = me.get("facets", [])

    # Find a facet ID for one of the authorized facet names.
    if facet_names:
        async with TestSessionFactory() as session:
            result = await session.execute(
                select(Facet.id).where(Facet.name == facet_names[0])
            )
            return result.scalar_one()

    # Fallback: if no facets, grant one dynamically for the test.
    # This handles the edge case where prior tests revoked all permissions.
    async with TestSessionFactory() as session:
        async with session.begin():
            # Find the sales role and any facet, then grant it.
            role_result = await session.execute(
                select(Role.id).where(Role.name == "sales")
            )
            role_id = role_result.scalar_one()
            facet_result = await session.execute(select(Facet.id).limit(1))
            facet_id = facet_result.scalar_one()
            # Grant if not already granted.
            from app.models import RoleFacet as RF
            existing = await session.execute(
                select(RF).where(RF.role_id == role_id, RF.facet_id == facet_id)
            )
            if existing.scalar_one_or_none() is None:
                session.add(RF(role_id=role_id, facet_id=facet_id))
            return facet_id


async def _get_unauthorized_facet_id(client, token: str) -> int:
    """Find a facet ID that the user is NOT authorised for.

    Queries the API for current permissions, then finds a facet
    that is not in the authorized list.
    """
    from tests.conftest import TestSessionFactory

    # Get the user's current authorized facets.
    resp = await client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    me = resp.json()
    facet_names = me.get("facets", [])

    # Find a facet that is NOT in the authorized list.
    async with TestSessionFactory() as session:
        if facet_names:
            result = await session.execute(
                select(Facet.id).where(Facet.name.notin_(facet_names)).limit(1)
            )
        else:
            result = await session.execute(select(Facet.id).limit(1))
        row = result.first()
        if row:
            return row[0]

    # If all facets are authorized, create a new one that isn't.
    async with TestSessionFactory() as session:
        async with session.begin():
            new_facet = Facet(name="test_unauthorized_facet", description="For test only")
            session.add(new_facet)
            await session.flush()
            return new_facet.id


# ═════════════════════════════════════════════════════════════════════
# Single Insert Tests
# ═════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_insert_to_authorized_facet_succeeds(client, sales_token):
    """A user with access to the target facet should be able to insert.

    The sales user has access to the 'customer_feedback' facet
    via the sales role, as seeded in conftest.py.
    """
    authorized_facet_id = await _get_authorized_facet_id(client, sales_token)
    resp = await client.post(
        "/data/insert",
        json={
            "facet_id": authorized_facet_id,
            "embedding": _dummy_embedding(),
            "content_text": "Test vector content",
            "source_label": "test_source",
        },
        headers={"Authorization": f"Bearer {sales_token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert "id" in data
    assert isinstance(data["id"], int)


@pytest.mark.asyncio
async def test_insert_to_unauthorized_facet_fails(client, sales_token):
    """A user without access to the target facet should get 403.

    The sales user does NOT have access to 'codebase_docs',
    only 'customer_feedback'.
    """
    unauthorized_facet_id = await _get_unauthorized_facet_id(client, sales_token)
    resp = await client.post(
        "/data/insert",
        json={
            "facet_id": unauthorized_facet_id,
            "embedding": _dummy_embedding(),
            "content_text": "Unauthorized insert attempt",
        },
        headers={"Authorization": f"Bearer {sales_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_insert_returns_401_without_token(client):
    """Insert endpoint must reject unauthenticated requests."""
    resp = await client.post(
        "/data/insert",
        json={
            "facet_id": 1,
            "embedding": _dummy_embedding(),
            "content_text": "No auth",
        },
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_insert_returns_422_for_wrong_dimension(client, admin_token):
    """Embedding dimension must match settings.vector_dimension."""
    resp = await client.post(
        "/data/insert",
        json={
            "facet_id": 1,
            "embedding": [1.0, 2.0, 3.0],  # Wrong dimension
            "content_text": "Bad dimension",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 422


# ═════════════════════════════════════════════════════════════════════
# Bulk Insert Tests
# ═════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_bulk_insert_by_non_admin_fails(client, sales_token):
    """Bulk insert requires admin privileges — non-admin gets 403."""
    authorized_facet_id = await _get_authorized_facet_id(client, sales_token)
    resp = await client.post(
        "/data/bulk-insert",
        json={
            "vectors": [
                {
                    "facet_id": authorized_facet_id,
                    "embedding": _dummy_embedding(),
                    "content_text": "Bulk item 1",
                },
            ]
        },
        headers={"Authorization": f"Bearer {sales_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_bulk_insert_by_admin_succeeds(client, admin_token):
    """Admin should be able to bulk-insert vectors."""
    from tests.conftest import TestSessionFactory

    # Look up both facet IDs dynamically.
    async with TestSessionFactory() as session:
        result = await session.execute(select(Facet.id).order_by(Facet.id))
        facet_ids = [row[0] for row in result.all()]

    # Use the first two facets (codebase_docs and customer_feedback).
    fid1 = facet_ids[0]
    fid2 = facet_ids[1] if len(facet_ids) > 1 else facet_ids[0]

    resp = await client.post(
        "/data/bulk-insert",
        json={
            "vectors": [
                {
                    "facet_id": fid1,
                    "embedding": _dummy_embedding(),
                    "content_text": "Bulk item 1",
                    "source_label": "bulk_test",
                },
                {
                    "facet_id": fid2,
                    "embedding": _dummy_embedding(),
                    "content_text": "Bulk item 2",
                },
            ]
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["inserted"] == 2
    assert len(data["ids"]) == 2


@pytest.mark.asyncio
async def test_bulk_insert_returns_401_without_token(client):
    """Bulk insert must reject unauthenticated requests."""
    resp = await client.post(
        "/data/bulk-insert",
        json={
            "vectors": [
                {
                    "facet_id": 1,
                    "embedding": _dummy_embedding(),
                    "content_text": "No auth",
                },
            ]
        },
    )
    assert resp.status_code == 401
