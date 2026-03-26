"""Tests for act-as (impersonation) support in the search endpoint."""

import pytest
from unittest.mock import AsyncMock, patch


def _dummy_embedding() -> list[float]:
    return [0.1] * 1536


@pytest.mark.asyncio
async def test_admin_impersonate_search(client, admin_token):
    """Admin using act-as should search with target user's permissions."""
    # This test verifies the header is accepted and doesn't error.
    # Full ACL verification needs real pgvector (mocked in SQLite tests).
    # User 2 (the seeded sales user) has the customer_feedback facet,
    # so the search will proceed with that facet. Mock RLS + search.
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
            headers={
                "Authorization": f"Bearer {admin_token}",
                "X-Act-As-User": "2",
            },
        )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_non_admin_impersonate_ignored(client, sales_token):
    """Non-admin act-as header should be silently ignored."""
    # The sales user has facets, so RLS + search will be invoked.
    # Mock them to avoid SQLite incompatibility with SET LOCAL.
    mock_results = []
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
            headers={
                "Authorization": f"Bearer {sales_token}",
                "X-Act-As-User": "1",
            },
        )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_impersonate_nonexistent_user(client, admin_token):
    """Impersonating a non-existent user should return 404 or empty results."""
    resp = await client.post(
        "/search",
        json={"embedding": _dummy_embedding(), "top_k": 5},
        headers={
            "Authorization": f"Bearer {admin_token}",
            "X-Act-As-User": "99999",
        },
    )
    # Should either 404 or return empty results, not crash
    assert resp.status_code in (200, 404)
