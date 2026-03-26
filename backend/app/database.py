"""
Async database engine and session factory with pool safety.

The engine connects as `app_user` (the RLS-restricted role).  Every
session starts with pool_pre_ping to detect stale connections and
resets to a clean state on return via pool_reset_on_return="rollback".
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings

# ── Engine ──────────────────────────────────────────────────────────
# pool_pre_ping:  issues a lightweight SELECT 1 before handing out a
#                 connection, transparently recycling dead ones.
# pool_reset_on_return: guarantees no transaction state leaks between
#                       requests (defense-in-depth alongside explicit
#                       commit / rollback in route handlers).
#
# SQLite (used in tests) does not support pool_size / max_overflow,
# so we conditionally build the engine kwargs.
_engine_kwargs: dict = {
    "pool_pre_ping": True,
}

if settings.database_url.startswith("sqlite"):
    # SQLite uses StaticPool by default for in-memory databases;
    # connection-pool tuning parameters are not applicable.
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # PostgreSQL (production) — tune the connection pool.
    _engine_kwargs["pool_reset_on_return"] = "rollback"
    _engine_kwargs["pool_size"] = 20
    _engine_kwargs["max_overflow"] = 10

engine = create_async_engine(settings.database_url, **_engine_kwargs)

# ── Session Factory ─────────────────────────────────────────────────
# expire_on_commit=False keeps loaded attributes available after commit
# without issuing lazy-load queries (which would fail outside a txn).
async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async session for FastAPI dependency injection.

    Routes needing RLS context must use ``async with db.begin():``
    before calling ``set_rls_context()`` so the SET LOCAL command
    is scoped to the transaction.
    """
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()
