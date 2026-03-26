"""
Audit logging helper — records actions to the ``audit_log`` table.

Every security-relevant event (login, permission change, data access)
should be recorded via ``log_action`` so that administrators can review
a complete activity trail.

The function flushes (but does not commit) so that the audit entry
participates in the caller's transaction — if the outer operation rolls
back, the audit row rolls back too, keeping the log consistent with
reality.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog


async def log_action(
    db: AsyncSession,
    user_id: int | None,
    action: str,
    resource_type: str | None = None,
    resource_id: int | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Insert an audit log entry and flush it to the database.

    Parameters
    ----------
    db : AsyncSession
        The current database session (should be inside a transaction).
    user_id : int or None
        The acting user's ID, or ``None`` for anonymous / system events.
    action : str
        Short verb describing the action (e.g. ``"login"``, ``"search"``).
    resource_type : str or None
        The type of resource affected (e.g. ``"user"``, ``"vector"``).
    resource_id : int or None
        The primary key of the affected resource, if applicable.
    ip_address : str or None
        The client's IP address (from ``request.client.host``).
    details : dict or None
        Arbitrary JSON context for forensic analysis.
    """
    entry = AuditLog(
        user_id=user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        ip_address=ip_address,
        details=details,
    )
    db.add(entry)
    await db.flush()
