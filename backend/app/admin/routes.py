"""
Admin CRUD routes for users, roles, facets, and permissions.

All endpoints require the ``require_admin`` dependency, ensuring only
users with the 'admin' role can access them.  Every mutation is recorded
in the audit log via ``log_action``.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import log_action
from app.auth.dependencies import UserContext, require_admin
from app.auth.provider import pwd_context
from app.database import get_db
from app.models import Facet, Role, RoleFacet, User, UserRole
from app.schemas import (
    FacetCreate,
    FacetResponse,
    FacetUpdate,
    PermissionGrant,
    RoleCreate,
    RoleResponse,
    RoleUpdate,
    UserCreate,
    UserResponse,
    UserUpdate,
)

logger = logging.getLogger("acl_vector_db.admin")

router = APIRouter()


# ── Helpers ──────────────────────────────────────────────────────────

def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _user_to_response(user: User) -> dict[str, Any]:
    """Convert a User ORM instance to a UserResponse-compatible dict."""
    return {
        "id": user.id,
        "username": user.username,
        "is_active": user.is_active,
        "roles": [r.name for r in user.roles],
        "created_at": user.created_at,
    }


# ═════════════════════════════════════════════════════════════════════
# Users
# ═════════════════════════════════════════════════════════════════════

@router.get("/users", response_model=list[UserResponse])
async def list_users(
    request: Request,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List all users with their roles."""
    result = await db.execute(select(User))
    users = result.scalars().all()
    return [_user_to_response(u) for u in users]


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    request: Request,
    body: UserCreate,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Create a new user with a bcrypt-hashed password."""
    # Check for duplicate username.
    existing = await db.execute(select(User).where(User.username == body.username))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{body.username}' already exists",
        )

    user = User(
        username=body.username,
        password_hash=pwd_context.hash(body.password),
        is_active=True,
    )
    db.add(user)
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="create_user",
        resource_type="user",
        resource_id=user.id,
        ip_address=_client_ip(request),
        details={"username": body.username},
    )
    await db.commit()

    # Re-fetch to get relationships loaded.
    result = await db.execute(select(User).where(User.id == user.id))
    user = result.scalar_one()
    return _user_to_response(user)


@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    request: Request,
    user_id: int,
    body: UserUpdate,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Update a user's active status and/or role assignments."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    changes: dict[str, Any] = {}

    if body.is_active is not None:
        changes["is_active"] = {"old": user.is_active, "new": body.is_active}
        user.is_active = body.is_active

    if body.role_ids is not None:
        # Replace all role assignments.
        await db.execute(delete(UserRole).where(UserRole.user_id == user_id))
        for rid in body.role_ids:
            db.add(UserRole(user_id=user_id, role_id=rid))
        changes["role_ids"] = body.role_ids

    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="update_user",
        resource_type="user",
        resource_id=user_id,
        ip_address=_client_ip(request),
        details=changes,
    )
    await db.commit()

    # Re-fetch to get updated relationships.
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one()
    return _user_to_response(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_200_OK)
async def delete_user(
    request: Request,
    user_id: int,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a user."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    username = user.username
    await db.delete(user)
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="delete_user",
        resource_type="user",
        resource_id=user_id,
        ip_address=_client_ip(request),
        details={"username": username},
    )
    await db.commit()

    return {"detail": f"User '{username}' deleted"}


# ═════════════════════════════════════════════════════════════════════
# Roles
# ═════════════════════════════════════════════════════════════════════

@router.get("/roles", response_model=list[RoleResponse])
async def list_roles(
    request: Request,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[Role]:
    """List all roles."""
    result = await db.execute(select(Role))
    return list(result.scalars().all())


@router.post("/roles", response_model=RoleResponse, status_code=status.HTTP_201_CREATED)
async def create_role(
    request: Request,
    body: RoleCreate,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Role:
    """Create a new role."""
    existing = await db.execute(select(Role).where(Role.name == body.name))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Role '{body.name}' already exists",
        )

    role = Role(name=body.name, description=body.description)
    db.add(role)
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="create_role",
        resource_type="role",
        resource_id=role.id,
        ip_address=_client_ip(request),
        details={"name": body.name},
    )
    await db.commit()

    return role


@router.put("/roles/{role_id}", response_model=RoleResponse)
async def update_role(
    request: Request,
    role_id: int,
    body: RoleUpdate,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Role:
    """Update a role's name and/or description."""
    result = await db.execute(select(Role).where(Role.id == role_id))
    role = result.scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    changes: dict[str, Any] = {}
    if body.name is not None:
        changes["name"] = {"old": role.name, "new": body.name}
        role.name = body.name
    if body.description is not None:
        changes["description"] = {"old": role.description, "new": body.description}
        role.description = body.description

    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="update_role",
        resource_type="role",
        resource_id=role_id,
        ip_address=_client_ip(request),
        details=changes,
    )
    await db.commit()

    return role


@router.delete("/roles/{role_id}", status_code=status.HTTP_200_OK)
async def delete_role(
    request: Request,
    role_id: int,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a role."""
    result = await db.execute(select(Role).where(Role.id == role_id))
    role = result.scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    role_name = role.name
    await db.delete(role)
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="delete_role",
        resource_type="role",
        resource_id=role_id,
        ip_address=_client_ip(request),
        details={"name": role_name},
    )
    await db.commit()

    return {"detail": f"Role '{role_name}' deleted"}


# ═════════════════════════════════════════════════════════════════════
# Facets
# ═════════════════════════════════════════════════════════════════════

@router.get("/facets", response_model=list[FacetResponse])
async def list_facets(
    request: Request,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[Facet]:
    """List all facets."""
    result = await db.execute(select(Facet))
    return list(result.scalars().all())


@router.post("/facets", response_model=FacetResponse, status_code=status.HTTP_201_CREATED)
async def create_facet(
    request: Request,
    body: FacetCreate,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Facet:
    """Create a new facet."""
    existing = await db.execute(select(Facet).where(Facet.name == body.name))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Facet '{body.name}' already exists",
        )

    facet = Facet(name=body.name, description=body.description)
    db.add(facet)
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="create_facet",
        resource_type="facet",
        resource_id=facet.id,
        ip_address=_client_ip(request),
        details={"name": body.name},
    )
    await db.commit()

    return facet


@router.put("/facets/{facet_id}", response_model=FacetResponse)
async def update_facet(
    request: Request,
    facet_id: int,
    body: FacetUpdate,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Facet:
    """Update a facet's name and/or description."""
    result = await db.execute(select(Facet).where(Facet.id == facet_id))
    facet = result.scalar_one_or_none()
    if facet is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facet not found")

    changes: dict[str, Any] = {}
    if body.name is not None:
        changes["name"] = {"old": facet.name, "new": body.name}
        facet.name = body.name
    if body.description is not None:
        changes["description"] = {"old": facet.description, "new": body.description}
        facet.description = body.description

    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="update_facet",
        resource_type="facet",
        resource_id=facet_id,
        ip_address=_client_ip(request),
        details=changes,
    )
    await db.commit()

    return facet


@router.delete("/facets/{facet_id}", status_code=status.HTTP_200_OK)
async def delete_facet(
    request: Request,
    facet_id: int,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Delete a facet."""
    result = await db.execute(select(Facet).where(Facet.id == facet_id))
    facet = result.scalar_one_or_none()
    if facet is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facet not found")

    facet_name = facet.name
    await db.delete(facet)
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="delete_facet",
        resource_type="facet",
        resource_id=facet_id,
        ip_address=_client_ip(request),
        details={"name": facet_name},
    )
    await db.commit()

    return {"detail": f"Facet '{facet_name}' deleted"}


# ═════════════════════════════════════════════════════════════════════
# Permissions (Role ↔ Facet mappings)
# ═════════════════════════════════════════════════════════════════════

@router.get("/permissions")
async def list_permissions(
    request: Request,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, int]]:
    """List all role-facet permission mappings."""
    result = await db.execute(select(RoleFacet))
    perms = result.scalars().all()
    return [{"role_id": p.role_id, "facet_id": p.facet_id} for p in perms]


@router.post("/permissions", status_code=status.HTTP_201_CREATED)
async def grant_permission(
    request: Request,
    body: PermissionGrant,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Grant a role access to a facet."""
    # Verify role exists.
    role_result = await db.execute(select(Role).where(Role.id == body.role_id))
    if role_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    # Verify facet exists.
    facet_result = await db.execute(select(Facet).where(Facet.id == body.facet_id))
    if facet_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Facet not found")

    # Check if mapping already exists.
    existing = await db.execute(
        select(RoleFacet).where(
            RoleFacet.role_id == body.role_id,
            RoleFacet.facet_id == body.facet_id,
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Permission already granted",
        )

    db.add(RoleFacet(role_id=body.role_id, facet_id=body.facet_id))
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="grant_permission",
        resource_type="role_facet",
        ip_address=_client_ip(request),
        details={"role_id": body.role_id, "facet_id": body.facet_id},
    )
    await db.commit()

    return {"detail": "Permission granted"}


@router.delete("/permissions", status_code=status.HTTP_200_OK)
async def revoke_permission(
    request: Request,
    body: PermissionGrant,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Revoke a role's access to a facet."""
    result = await db.execute(
        select(RoleFacet).where(
            RoleFacet.role_id == body.role_id,
            RoleFacet.facet_id == body.facet_id,
        )
    )
    mapping = result.scalar_one_or_none()
    if mapping is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Permission mapping not found",
        )

    await db.delete(mapping)
    await db.flush()

    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="revoke_permission",
        resource_type="role_facet",
        ip_address=_client_ip(request),
        details={"role_id": body.role_id, "facet_id": body.facet_id},
    )
    await db.commit()

    return {"detail": "Permission revoked"}
