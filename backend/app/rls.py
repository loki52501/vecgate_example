"""RLS context manager — sets session variable within transaction."""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def set_rls_context(session: AsyncSession, facet_ids: list[int]) -> None:
    """Set the RLS session variable for the current transaction.
    MUST be called within an active transaction (session.begin()).
    Uses SET LOCAL so the variable is scoped to this transaction only."""
    if not facet_ids:
        facet_csv = ""
    else:
        facet_csv = ",".join(str(fid) for fid in facet_ids)
    await session.execute(
        text("SELECT set_config('app.current_user_facets', :facets, true)"),
        {"facets": facet_csv},
    )
