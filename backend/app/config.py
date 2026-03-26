"""
Application configuration loaded from environment variables.

Uses pydantic-settings to parse and validate all configuration values
at startup. Missing required vars (database_url, jwt_secret) will
cause an immediate, descriptive error rather than a silent failure
at request time.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration object — one instance shared app-wide."""

    model_config = SettingsConfigDict(
        # Load from .env file if present; real deployments use env vars.
        env_file=".env",
        env_file_encoding="utf-8",
        # Allow extra env vars without raising validation errors.
        extra="ignore",
    )

    # ── Database ────────────────────────────────────────────────────
    # Must be an asyncpg connection string, e.g.:
    #   postgresql+asyncpg://app_user:pass@localhost:5432/acl_vectors
    database_url: str

    # ── JWT Authentication ──────────────────────────────────────────
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30

    # ── CORS ────────────────────────────────────────────────────────
    # Restrict to the frontend origin; override in production.
    cors_origin: str = "http://localhost:3000"

    # ── Rate Limiting ───────────────────────────────────────────────
    # slowapi format, e.g. "5/minute"
    login_rate_limit: str = "5/minute"
    search_rate_limit: str = "60/minute"

    # ── Pagination ──────────────────────────────────────────────────
    default_page_size: int = 50
    max_page_size: int = 200

    # ── Vector Configuration ────────────────────────────────────────
    # Must match the embedding model's output dimensionality.
    vector_dimension: int = 1536
    max_top_k: int = 100


# Singleton used throughout the application via `from app.config import settings`.
settings = Settings()
