"""Data insert routes for vectors.

Endpoints:
  POST /data/insert      — Insert a single vector into an authorised facet
  POST /data/bulk-insert — Bulk insert vectors (admin only)

ACL enforcement:
  - Single insert checks that the target facet_id is in the user's
    authorised facet list.
  - Bulk insert requires admin privileges.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import log_action
from app.auth.dependencies import UserContext, get_user_permissions, require_admin
from app.database import get_db
from app.models import VectorRecord
from app.schemas import BulkVectorInsert, VectorInsert

# ── Logging ───────────────────────────────────────────────────────────
logger = logging.getLogger("acl_vector_db.data")

# ── Router ────────────────────────────────────────────────────────────
router = APIRouter()


# ══════════════════════════════════════════════════════════════════════
# POST /data/insert — Single vector insert
# ══════════════════════════════════════════════════════════════════════

@router.post("/insert", status_code=status.HTTP_201_CREATED)
async def insert_vector(
    request: Request,
    body: VectorInsert,
    ctx: UserContext = Depends(get_user_permissions),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Insert a single vector into an authorised facet.

    ACL check: the target ``facet_id`` must be in the user's authorised
    facet list (resolved from their roles).  Returns 403 if the user
    is not authorised to write to the specified facet.

    Request body (VectorInsert):
      - facet_id: int — target facet
      - embedding: list[float] — must match vector_dimension
      - content_text: str — text content associated with the embedding
      - source_label: optional str — provenance tag

    Returns:
      - id: int — the newly created vector's database ID
    """
    # ACL gate: user must be authorised for the target facet.
    if body.facet_id not in ctx.facet_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to insert into this facet",
        )

    # Create the vector record.
    vector = VectorRecord(
        facet_id=body.facet_id,
        embedding=body.embedding,
        content_text=body.content_text,
        source_label=body.source_label,
    )
    db.add(vector)
    await db.flush()  # Flush to generate the PK.

    # Audit the insert action.
    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="insert",
        resource_type="vector",
        resource_id=vector.id,
    )
    await db.commit()

    logger.info(
        "User %s inserted vector %s into facet %s.",
        ctx.user_id, vector.id, body.facet_id,
    )

    return {"id": vector.id}


# ══════════════════════════════════════════════════════════════════════
# POST /data/bulk-insert — Bulk vector insert (admin only)
# ══════════════════════════════════════════════════════════════════════

@router.post("/bulk-insert", status_code=status.HTTP_201_CREATED)
async def bulk_insert(
    request: Request,
    body: BulkVectorInsert,
    ctx: UserContext = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Bulk insert vectors — admin only.

    Accepts a list of VectorInsert payloads and inserts them all in a
    single transaction.  Only users with the 'admin' role can use this
    endpoint (enforced by ``require_admin`` dependency).

    Request body (BulkVectorInsert):
      - vectors: list[VectorInsert]

    Returns:
      - inserted: int — number of vectors inserted
      - ids: list[int] — the new vector IDs
    """
    ids: list[int] = []

    for item in body.vectors:
        vector = VectorRecord(
            facet_id=item.facet_id,
            embedding=item.embedding,
            content_text=item.content_text,
            source_label=item.source_label,
        )
        db.add(vector)
        await db.flush()  # Flush to generate PK for each record.
        ids.append(vector.id)

    # Audit the bulk insert as a single action.
    await log_action(
        db=db,
        user_id=ctx.user_id,
        action="bulk_insert",
        resource_type="vector",
        details={"count": len(ids), "ids": ids},
    )
    await db.commit()

    logger.info(
        "Admin %s bulk-inserted %d vectors.",
        ctx.user_id, len(ids),
    )

    return {"inserted": len(ids), "ids": ids}
