"""
SQLAlchemy ORM models for the ACL vector database.

All seven tables are defined here using the modern ``mapped_column``
declarative style.  The schema mirrors the SQL migrations applied by
the ``acl_admin`` role in Task 1.

Table overview:
  users           – application users (credentials + active flag)
  roles           – named permission groups
  user_roles      – many-to-many join between users and roles
  facets          – fine-grained permission labels attached to vectors
  role_facets     – many-to-many join between roles and facets
  vectors         – embeddings with per-row facet ownership (RLS target)
  audit_log       – immutable append-only log of security-relevant events
"""

from __future__ import annotations

import datetime
from typing import Any, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


# ── Base ────────────────────────────────────────────────────────────
class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""

    pass


# ── Users ───────────────────────────────────────────────────────────
class User(Base):
    """An application user with hashed credentials."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ── Relationships ───────────────────────────────────────────────
    # Navigate to Role objects through the user_roles association table.
    roles: Mapped[list[Role]] = relationship(
        "Role",
        secondary="user_roles",
        back_populates="users",
        lazy="selectin",
    )


# ── Roles ───────────────────────────────────────────────────────────
class Role(Base):
    """A named permission group (e.g. 'analyst', 'engineer')."""

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ── Relationships ───────────────────────────────────────────────
    users: Mapped[list[User]] = relationship(
        "User",
        secondary="user_roles",
        back_populates="roles",
        lazy="selectin",
    )
    facets: Mapped[list[Facet]] = relationship(
        "Facet",
        secondary="role_facets",
        back_populates="roles",
        lazy="selectin",
    )


# ── User ↔ Role Association ────────────────────────────────────────
class UserRole(Base):
    """Many-to-many join table linking users to roles."""

    __tablename__ = "user_roles"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )


# ── Facets ──────────────────────────────────────────────────────────
class Facet(Base):
    """A fine-grained permission label attached to vectors.

    Facets are the atoms of the ACL system.  A user can only see
    vectors whose facet is granted to at least one of the user's roles.
    """

    __tablename__ = "facets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False, index=True
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ── Relationships ───────────────────────────────────────────────
    roles: Mapped[list[Role]] = relationship(
        "Role",
        secondary="role_facets",
        back_populates="facets",
        lazy="selectin",
    )


# ── Role ↔ Facet Association ───────────────────────────────────────
class RoleFacet(Base):
    """Many-to-many join table linking roles to facets."""

    __tablename__ = "role_facets"

    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    facet_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facets.id", ondelete="RESTRICT"), primary_key=True
    )


# ── Vectors ─────────────────────────────────────────────────────────
class VectorRecord(Base):
    """A stored embedding with facet-based access control.

    Row-Level Security (RLS) policies in PostgreSQL restrict visibility
    to rows whose ``facet_id`` is granted to the requesting user's roles.
    """

    __tablename__ = "vectors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    facet_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("facets.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # pgvector column — 1536-dim to match OpenAI ada-002 / text-embedding-3-small.
    embedding = mapped_column(Vector(1536), nullable=False)
    content_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_label: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # ── Relationships ───────────────────────────────────────────────
    facet: Mapped[Facet] = relationship("Facet", lazy="selectin")


# ── Audit Log ───────────────────────────────────────────────────────
class AuditLog(Base):
    """Immutable, append-only log for security-relevant events.

    Entries record who did what, to which resource, and from where.
    The ``details`` column stores arbitrary JSON context (e.g. diff of
    changed fields) for forensic analysis.
    """

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    resource_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    resource_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(INET, nullable=True)
    details: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    timestamp: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Index for common query patterns: "show me all actions by user X".
    __table_args__ = (
        Index("ix_audit_log_user_action", "user_id", "action"),
    )
