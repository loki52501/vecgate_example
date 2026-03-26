"""Search and vector browsing routes.

Endpoints:
  POST /search   — ACL-filtered vector similarity search (rate limited)
  GET  /vectors  — Paginated vector browse with optional facet filter

Both endpoints enforce ACL via RLS context and the user's authorised
facet list resolved from ``get_user_permissions``.
"""

import logging
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import log_action
from app.auth.dependencies import UserContext, get_user_permissions
from app.config import settings
from app.database import get_db
from app.models import Facet, Role, RoleFacet, UserRole, VectorRecord
from app.rate_limit import limiter
from app.rls import set_rls_context
from app.schemas import SearchRequest
from app.search.engine import fan_out_search

# ── Logging ───────────────────────────────────────────────────────────
logger = logging.getLogger("acl_vector_db.search")

# ── Router ────────────────────────────────────────────────────────────
router = APIRouter()


# ══════════════════════════════════════════════════════════════════════
# POST /search — ACL-filtered vector similarity search
# ══════════════════════════════════════════════════════════════════════

@router.post("/search")
@limiter.limit(settings.search_rate_limit)
async def search_vectors(
    request: Request,
    req: SearchRequest = Body(...),
    ctx: UserContext = Depends(get_user_permissions),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """ACL-filtered vector similarity search.

    The user's authorised facet IDs are passed to the fan-out-and-merge
    search engine, which queries each facet's partial HNSW index
    sequentially and merges results by cosine distance.

    Rate limited to ``settings.search_rate_limit`` (default 60/minute)
    to protect against abuse.

    Request body (SearchRequest):
      - embedding: list[float] — query vector (must match vector_dimension)
      - top_k: int — number of results (1..max_top_k, default 10)

    Returns:
      - results: list of {id, facet_name, content_text, source_label, distance}
    """
    # ── Act-as (impersonation) support ──────────────────────────────
    # If the caller is an admin and provides X-Act-As-User, resolve the
    # target user's facet_ids and use those for the search instead.
    effective_facet_ids = ctx.facet_ids
    act_as_user_id = request.headers.get("X-Act-As-User")

    if act_as_user_id and "admin" in ctx.role_names:
        try:
            target_user_id = int(act_as_user_id)
        except (ValueError, TypeError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="X-Act-As-User must be an integer user ID",
            )

        # Resolve target user's facet_ids from DB.
        from sqlalchemy import select as sa_select
        target_role_result = await db.execute(
            select(Role.id)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == target_user_id)
        )
        target_role_ids = [row[0] for row in target_role_result.all()]

        if not target_role_ids:
            # Target user has no roles — could be non-existent or has no roles.
            # Check if user actually exists.
            from app.models import User
            user_result = await db.execute(
                select(User.id).where(User.id == target_user_id)
            )
            if user_result.scalar_one_or_none() is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Target user {target_user_id} not found",
                )
            effective_facet_ids = []
        else:
            target_facet_result = await db.execute(
                select(RoleFacet.facet_id)
                .where(RoleFacet.role_id.in_(target_role_ids))
                .distinct()
            )
            effective_facet_ids = [row[0] for row in target_facet_result.all()]

        # Audit the impersonation action.
        await log_action(
            db=db,
            user_id=ctx.user_id,
            action="impersonate",
            details={
                "admin_user_id": ctx.user_id,
                "target_user_id": target_user_id,
            },
        )
        logger.info(
            "Admin %s impersonating user %s for search.",
            ctx.user_id, target_user_id,
        )
    # If header present but caller is NOT admin, silently ignore it.

    # Guard: user must have at least one authorised facet to search.
    if not effective_facet_ids:
        return {"results": []}

    # Set RLS context and run the fan-out search.
    # NOTE: The session may already have an active transaction from
    # the get_user_permissions dependency, so we use the existing one
    # rather than calling db.begin() which would raise InvalidRequestError.
    await set_rls_context(db, effective_facet_ids)
    results = await fan_out_search(db, effective_facet_ids, req.embedding, req.top_k)

    # Audit the search action (flushes within the transaction).
    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="search",
        details={"top_k": req.top_k, "results": len(results)},
    )
    await db.commit()
    logger.info(
        "User %s searched (top_k=%d, results=%d).",
        ctx.user_id, req.top_k, len(results),
    )

    return {"results": results}


# ══════════════════════════════════════════════════════════════════════
# GET /vectors — Paginated vector browse (ACL-filtered)
# ══════════════════════════════════════════════════════════════════════

@router.get("/vectors")
async def browse_vectors(
    request: Request,
    page: int = 1,
    page_size: int = 50,
    facet_id: Optional[int] = None,
    ctx: UserContext = Depends(get_user_permissions),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Paginated vector browse — ACL-filtered via RLS.

    Query parameters:
      - page: int (default 1) — page number (1-based)
      - page_size: int (default 50, max settings.max_page_size)
      - facet_id: optional int — filter to a specific facet

    Returns:
      - vectors: list of vector dicts
      - total: int — total matching records
      - page: int
      - page_size: int
    """
    # Clamp page_size to the configured maximum.
    page_size = min(max(page_size, 1), settings.max_page_size)
    # Ensure page is at least 1.
    page = max(page, 1)
    offset = (page - 1) * page_size

    # NOTE: The session may already have an active transaction from
    # the get_user_permissions dependency, so we reuse it rather than
    # calling db.begin() which would raise InvalidRequestError.
    await set_rls_context(db, ctx.facet_ids)

    # Build the query with optional facet filter.
    query = select(VectorRecord).join(Facet)
    if facet_id is not None:
        # Validate the user is authorised for this specific facet.
        if facet_id not in ctx.facet_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to browse this facet",
            )
        query = query.where(VectorRecord.facet_id == facet_id)

    # Order deterministically by ID for stable pagination.
    query = query.order_by(VectorRecord.id).offset(offset).limit(page_size)
    result = await db.execute(query)
    vectors = result.scalars().all()

    # Count total matching records for pagination metadata.
    count_query = select(func.count(VectorRecord.id))
    if facet_id is not None:
        count_query = count_query.where(VectorRecord.facet_id == facet_id)
    total = (await db.execute(count_query)).scalar()

    # Format each vector for the response.
    vector_list = [
        {
            "id": v.id,
            "facet_id": v.facet_id,
            "facet_name": v.facet.name if v.facet else None,
            "content_text": v.content_text,
            "source_label": v.source_label,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in vectors
    ]

    return {
        "vectors": vector_list,
        "total": total,
        "page": page,
        "page_size": page_size,
    }
