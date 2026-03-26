"""Tests for the vector search endpoint.

Since tests use SQLite (no pgvector), we mock the search engine's
``fan_out_search`` function for tests that would hit the actual
cosine distance operator.  Validation tests (dimension, top_k bounds,
auth) exercise the real endpoint logic without requiring pgvector.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio

from app.config import settings
from app.rls import set_rls_context


# ── Helper: build a dummy embedding of the correct dimension ─────────

def _dummy_embedding(dim: int | None = None) -> list[float]:
    """Return a zero-vector of the configured dimension."""
    return [0.0] * (dim or settings.vector_dimension)


# ═════════════════════════════════════════════════════════════════════
# Validation Tests (no DB / pgvector needed)
# ═════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_search_returns_401_without_token(client):
    """Search endpoint must reject unauthenticated requests."""
    resp = await client.post(
        "/search",
        json={"embedding": _dummy_embedding(), "top_k": 10},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_search_returns_422_for_wrong_embedding_dimension(client, admin_token):
    """Embedding dimension must match settings.vector_dimension."""
    # Send an embedding that is too short (3 dims instead of 1536).
    resp = await client.post(
        "/search",
        json={"embedding": [1.0, 2.0, 3.0], "top_k": 10},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_search_returns_422_for_top_k_too_large(client, admin_token):
    """top_k must not exceed settings.max_top_k (default 100)."""
    resp = await client.post(
        "/search",
        json={"embedding": _dummy_embedding(), "top_k": 999},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_search_returns_422_for_top_k_zero(client, admin_token):
    """top_k must be at least 1."""
    resp = await client.post(
        "/search",
        json={"embedding": _dummy_embedding(), "top_k": 0},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 422


# ═════════════════════════════════════════════════════════════════════
# Search with mocked engine (bypasses pgvector)
# ═════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_search_returns_200_with_valid_token(client, admin_token):
    """Valid search request should return 200 with results list."""
    # Mock the fan_out_search to avoid hitting pgvector's <=> operator.
    mock_results = [
        {
            "id": 1,
            "facet_id": 1,
            "facet_name": "test_facet",
            "content_text": "test content",
            "source_label": "test",
            "distance": 0.1,
        }
    ]
    with patch(
        "app.search.routes.fan_out_search",
        new_callable=AsyncMock,
        return_value=mock_results,
    ), patch(
        "app.search.routes.set_rls_context",
        new_callable=AsyncMock,
    ):
        resp = await client.post(
            "/search",
            json={"embedding": _dummy_embedding(), "top_k": 5},
            headers={"Authorization": f"Bearer {admin_token}"},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert "results" in data
    assert isinstance(data["results"], list)


@pytest.mark.asyncio
async def test_search_returns_empty_results_for_user_with_no_facets(
    client, engineer_token
):
    """A user with no authorised facets should get an empty result set.

    The engineer role has no facets assigned in the test seed data,
    so the search should short-circuit and return [].
    """
    resp = await client.post(
        "/search",
        json={"embedding": _dummy_embedding(), "top_k": 10},
        headers={"Authorization": f"Bearer {engineer_token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["results"] == []


# ═════════════════════════════════════════════════════════════════════
# Browse vectors endpoint
# ═════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_browse_vectors_returns_401_without_token(client):
    """Browse endpoint must reject unauthenticated requests."""
    resp = await client.get("/vectors")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_browse_vectors_returns_200(client, admin_token):
    """Browse endpoint should return paginated response structure."""
    # Mock set_rls_context because SET LOCAL is PostgreSQL-specific
    # and not supported by the SQLite test backend.
    with patch(
        "app.search.routes.set_rls_context",
        new_callable=AsyncMock,
    ):
        resp = await client.get(
            "/vectors",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert "vectors" in data
    assert "total" in data
    assert "page" in data
    assert "page_size" in data
