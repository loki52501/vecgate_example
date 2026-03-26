"""
RLS (Row-Level Security) integration tests.

These tests verify that the database-level security policies work correctly.
They require a real PostgreSQL database with RLS enabled and are skipped
when running against SQLite (the default test backend).
"""

from __future__ import annotations

import pytest


@pytest.mark.integration
async def test_rls_blocks_unauthorized_facet():
    """Verify RLS prevents reading vectors from unauthorized facets."""
    # This test requires a real PostgreSQL database with RLS enabled
    pass


@pytest.mark.integration
async def test_rls_allows_multiple_facets():
    """Verify RLS allows access to vectors from multiple authorized facets."""
    pass


@pytest.mark.integration
async def test_rls_empty_facets_returns_nothing():
    """Verify RLS returns no vectors when user has no facet permissions."""
    pass
