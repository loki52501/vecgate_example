"""
Shared test fixtures for the ACL Vector Database test suite.

Uses an in-memory SQLite database (via aiosqlite) so tests run without
a live PostgreSQL instance.  The ``get_db`` dependency is overridden to
use the test session, and all tables are created fresh for each test
session.

Fixtures provided:
  - ``app``            — the FastAPI application with dependency overrides
  - ``client``         — an ``httpx.AsyncClient`` bound to the test app
  - ``admin_token``    — a valid JWT for the seeded admin user
  - ``sales_token``    — a valid JWT for a user with the 'sales' role
  - ``user_token``     — alias for ``sales_token`` (non-admin user)
  - ``engineer_token`` — a valid JWT for a user with the 'engineer' role
"""

from __future__ import annotations

import os

# ── Environment overrides ─────────────────────────────────────────────
# Set test-friendly environment variables BEFORE importing app modules
# so that ``Settings()`` picks them up.
os.environ["DATABASE_URL"] = "sqlite+aiosqlite://"
os.environ["JWT_SECRET"] = "test_jwt_secret"
os.environ["JWT_ALGORITHM"] = "HS256"
os.environ["JWT_EXPIRE_MINUTES"] = "30"
os.environ["LOGIN_RATE_LIMIT"] = "100/minute"

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, String
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base, Facet, Role, RoleFacet, User, UserRole
from app.auth.provider import pwd_context


# ── Test database engine (in-memory SQLite) ──────────────────────────
test_engine = create_async_engine(
    "sqlite+aiosqlite://",
    connect_args={"check_same_thread": False},
)

# PostgreSQL-specific column types (INET, JSONB) must be mapped to
# SQLite-compatible types when DDL is emitted against the test engine.
# This listener intercepts CREATE TABLE and swaps unsupported types.
@event.listens_for(Base.metadata, "column_reflect")
def _reflect_col(inspector, table, column_info):
    pass  # Not needed for create_all, but kept as a hook point.


# Monkey-patch INET and JSONB to compile as TEXT / JSON for SQLite.
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.ext.compiler import compiles

@compiles(INET, "sqlite")
def _compile_inet_sqlite(type_, compiler, **kw):
    return "TEXT"

@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"

# pgvector's Vector type is not available in SQLite — compile as TEXT.
from pgvector.sqlalchemy import Vector as PgVector

@compiles(PgVector, "sqlite")
def _compile_vector_sqlite(type_, compiler, **kw):
    return "TEXT"

TestSessionFactory = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def override_get_db():
    """Dependency override: yield a test session instead of the real DB."""
    async with TestSessionFactory() as session:
        try:
            yield session
        finally:
            await session.close()


# ── App fixture ──────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="session")
async def app():
    """Create the FastAPI app with test database overrides.

    Tables are created once per test session.  The ``get_db`` dependency
    is replaced so all routes use the in-memory SQLite database.
    """
    # Create all tables in the test database.
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Seed the admin user and role (mirrors main.py startup logic).
    async with TestSessionFactory() as session:
        async with session.begin():
            admin_role = Role(name="admin", description="Full system administrator")
            session.add(admin_role)
            await session.flush()

            admin_user = User(
                username="admin",
                password_hash=pwd_context.hash("admin123"),
                is_active=True,
            )
            session.add(admin_user)
            await session.flush()

            session.add(UserRole(user_id=admin_user.id, role_id=admin_role.id))

            # Seed 'sales' role with a facet mapping for permission tests.
            sales_role = Role(name="sales", description="Sales team member")
            session.add(sales_role)
            await session.flush()

            codebase_facet = Facet(name="codebase_docs", description="Source code documentation")
            feedback_facet = Facet(name="customer_feedback", description="Customer feedback data")
            session.add(codebase_facet)
            session.add(feedback_facet)
            await session.flush()

            # Grant sales -> customer_feedback so revoke test can remove it.
            session.add(RoleFacet(role_id=sales_role.id, facet_id=feedback_facet.id))

    # Import the app and override the DB dependency.
    from app.database import get_db
    from app.main import app as fastapi_app

    fastapi_app.dependency_overrides[get_db] = override_get_db

    yield fastapi_app

    # Clean up overrides after the session.
    fastapi_app.dependency_overrides.clear()

    # Drop all tables.
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ── HTTP client fixture ──────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(app):
    """Provide an async HTTP client bound to the test FastAPI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Helper: login and return token ────────────────────────────────────

async def _login(client: AsyncClient, username: str, password: str) -> str:
    """POST to /auth/login and return the access_token string."""
    resp = await client.post(
        "/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return resp.json()["access_token"]


# ── Helper: create a user with a role directly in the DB ──────────────

async def _create_user_with_role(
    username: str,
    password: str,
    role_name: str,
    role_description: str = "",
) -> None:
    """Insert a user and role directly into the test database."""
    async with TestSessionFactory() as session:
        async with session.begin():
            # Create or find the role.
            from sqlalchemy import select

            result = await session.execute(
                select(Role).where(Role.name == role_name)
            )
            role = result.scalar_one_or_none()
            if role is None:
                role = Role(name=role_name, description=role_description)
                session.add(role)
                await session.flush()

            # Create the user.
            result = await session.execute(
                select(User).where(User.username == username)
            )
            user = result.scalar_one_or_none()
            if user is None:
                user = User(
                    username=username,
                    password_hash=pwd_context.hash(password),
                    is_active=True,
                )
                session.add(user)
                await session.flush()

                # Assign the role.
                session.add(UserRole(user_id=user.id, role_id=role.id))


# ── Token fixtures ───────────────────────────────────────────────────

@pytest_asyncio.fixture
async def admin_token(client) -> str:
    """Login as the seeded admin user and return a valid JWT."""
    return await _login(client, "admin", "admin123")


@pytest_asyncio.fixture
async def sales_token(client) -> str:
    """Create a sales user, login, and return a valid JWT."""
    await _create_user_with_role(
        "alice_sales", "password123", "sales", "Sales team member"
    )
    return await _login(client, "alice_sales", "password123")


@pytest_asyncio.fixture
async def user_token(sales_token) -> str:
    """Alias for ``sales_token`` — a non-admin user token."""
    return sales_token


@pytest_asyncio.fixture
async def engineer_token(client) -> str:
    """Create an engineer user, login, and return a valid JWT."""
    await _create_user_with_role(
        "bob_engineer", "password123", "engineer", "Engineering team member"
    )
    return await _login(client, "bob_engineer", "password123")
