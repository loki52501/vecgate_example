"""
Pydantic request / response schemas with field-level validation.

Every schema enforces strict constraints so invalid data is rejected
at the API boundary — before it reaches the database or business logic.
"""

from __future__ import annotations

import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import settings


# ═══════════════════════════════════════════════════════════════════
# Auth
# ═══════════════════════════════════════════════════════════════════

class LoginRequest(BaseModel):
    """Credentials submitted to the /auth/login endpoint."""

    username: str = Field(..., max_length=255)
    password: str = Field(..., max_length=128)


class TokenResponse(BaseModel):
    """JWT bearer token returned after successful authentication."""

    access_token: str
    token_type: str = "bearer"


# ═══════════════════════════════════════════════════════════════════
# Users
# ═══════════════════════════════════════════════════════════════════

class UserCreate(BaseModel):
    """Payload for creating a new user account."""

    username: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8)


class UserResponse(BaseModel):
    """Public representation of a user (never exposes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    is_active: bool
    roles: list[str]
    created_at: datetime.datetime


class UserUpdate(BaseModel):
    """Partial update payload for an existing user."""

    is_active: Optional[bool] = None
    role_ids: Optional[list[int]] = None


# ═══════════════════════════════════════════════════════════════════
# Roles
# ═══════════════════════════════════════════════════════════════════

class RoleCreate(BaseModel):
    """Payload for creating a new role."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None


class RoleResponse(BaseModel):
    """Public representation of a role."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str]
    created_at: datetime.datetime


class RoleUpdate(BaseModel):
    """Partial update payload for an existing role."""

    name: Optional[str] = None
    description: Optional[str] = None


# ═══════════════════════════════════════════════════════════════════
# Facets
# ═══════════════════════════════════════════════════════════════════

class FacetCreate(BaseModel):
    """Payload for creating a new facet (permission label)."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None


class FacetResponse(BaseModel):
    """Public representation of a facet."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: Optional[str]
    created_at: datetime.datetime


class FacetUpdate(BaseModel):
    """Partial update payload for an existing facet."""

    name: Optional[str] = None
    description: Optional[str] = None


# ═══════════════════════════════════════════════════════════════════
# Permissions
# ═══════════════════════════════════════════════════════════════════

class PermissionGrant(BaseModel):
    """Grant a role access to a facet."""

    role_id: int
    facet_id: int


# ═══════════════════════════════════════════════════════════════════
# Vectors
# ═══════════════════════════════════════════════════════════════════

class VectorInsert(BaseModel):
    """Single embedding to store, tagged with a facet for ACL."""

    facet_id: int
    embedding: list[float]
    content_text: str
    source_label: Optional[str] = None

    @field_validator("embedding")
    @classmethod
    def embedding_dimension_must_match(cls, v: list[float]) -> list[float]:
        """Reject embeddings whose dimension doesn't match the configured size."""
        if len(v) != settings.vector_dimension:
            raise ValueError(
                f"Embedding must have exactly {settings.vector_dimension} dimensions, "
                f"got {len(v)}"
            )
        return v


class BulkVectorInsert(BaseModel):
    """Batch insertion of multiple embeddings in one request."""

    vectors: list[VectorInsert] = Field(..., max_length=1000)


# ═══════════════════════════════════════════════════════════════════
# Search
# ═══════════════════════════════════════════════════════════════════

class SearchRequest(BaseModel):
    """Nearest-neighbour search query."""

    embedding: list[float]
    top_k: int = Field(default=10, ge=1, le=settings.max_top_k)

    @field_validator("embedding")
    @classmethod
    def search_embedding_dimension(cls, v: list[float]) -> list[float]:
        """Reject query embeddings whose dimension doesn't match."""
        if len(v) != settings.vector_dimension:
            raise ValueError(
                f"Embedding must have exactly {settings.vector_dimension} dimensions, "
                f"got {len(v)}"
            )
        return v


class SearchResult(BaseModel):
    """A single nearest-neighbour hit."""

    id: int
    facet_name: str
    content_text: str
    source_label: Optional[str]
    distance: float


class SearchResponse(BaseModel):
    """Wrapper for a list of search results."""

    results: list[SearchResult]


# ═══════════════════════════════════════════════════════════════════
# Errors
# ═══════════════════════════════════════════════════════════════════

class ErrorResponse(BaseModel):
    """Standard error envelope returned by all error handlers."""

    error_code: str
    message: str
