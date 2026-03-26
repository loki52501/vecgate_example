"""Tests for the admin CRUD endpoints."""

from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_create_user(client, admin_token):
    resp = await client.post(
        "/admin/users",
        json={"username": "testuser", "password": "secure123"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201
    assert resp.json()["username"] == "testuser"


@pytest.mark.asyncio
async def test_create_user_non_admin_forbidden(client, sales_token):
    resp = await client.post(
        "/admin/users",
        json={"username": "test2", "password": "secure123"},
        headers={"Authorization": f"Bearer {sales_token}"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_list_users(client, admin_token):
    resp = await client.get(
        "/admin/users",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_crud_roles(client, admin_token):
    resp = await client.post(
        "/admin/roles",
        json={"name": "test_role", "description": "A test role"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_crud_facets(client, admin_token):
    resp = await client.post(
        "/admin/facets",
        json={"name": "test_facet", "description": "A test facet"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_grant_permission(client, admin_token):
    # Get role and facet IDs first
    roles = (
        await client.get(
            "/admin/roles",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    ).json()
    facets = (
        await client.get(
            "/admin/facets",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    ).json()
    sales_role = next(r for r in roles if r["name"] == "sales")
    codebase_facet = next(f for f in facets if f["name"] == "codebase_docs")
    resp = await client.post(
        "/admin/permissions",
        json={"role_id": sales_role["id"], "facet_id": codebase_facet["id"]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_revoke_permission(client, admin_token):
    roles = (
        await client.get(
            "/admin/roles",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    ).json()
    facets = (
        await client.get(
            "/admin/facets",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    ).json()
    sales_role = next(r for r in roles if r["name"] == "sales")
    feedback_facet = next(f for f in facets if f["name"] == "customer_feedback")
    resp = await client.request(
        "DELETE",
        "/admin/permissions",
        json={"role_id": sales_role["id"], "facet_id": feedback_facet["id"]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 200
