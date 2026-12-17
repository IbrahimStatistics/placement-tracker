"""Environment-backed application settings with strict validation."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_DIR = Path(__file__).resolve().parents[3]
_API_DIR = Path(__file__).resolve().parents[2]

_PLACEHOLDER_ADMIN_KEY = "replace-with-strong-admin-key"
_PLACEHOLDER_TOKEN_SECRET = "replace-with-at-least-32-character-random-secret"


def normalize_postgres_url(url: str) -> str:
    """Normalize postgres/postgresql connection URLs to use the psycopg driver."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Settings(BaseSettings):
    """Typed configuration loaded from environment variables and optional .env files."""

    model_config = SettingsConfigDict(
        env_file=(_ROOT_DIR / ".env", _API_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    env: Literal["development", "production", "test"] = "development"
    database_url: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/placement_tracker"
    )
    cors_origins: str = Field(default="http://localhost:5173,http://127.0.0.1:5173")
    roster_sizes_json: str = Field(default="{}")

    admin_key: str = Field(default="")
    token_secret: str = Field(default="")
    token_ttl_minutes: int = Field(default=60, ge=1, le=1440)

    default_page_size: int = 25
    max_page_size: int = 100
    recent_placements_limit: int = 10

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        normalized = normalize_postgres_url(value)
        if not normalized:
            raise ValueError("DATABASE_URL must not be empty")
        return normalized

    @model_validator(mode="after")
    def _validate_production_constraints(self) -> "Settings":
        if self.env == "production":
            origins = self.allowed_origins
            if not origins:
                raise ValueError("CORS_ORIGINS must be explicitly set in production")
            for origin in origins:
                if origin == "*":
                    raise ValueError("Wildcard CORS origin is forbidden in production")
                if "localhost" in origin or "127.0.0.1" in origin:
                    raise ValueError("Localhost CORS origins are forbidden in production")
            cleaned_admin_key = self.admin_key.strip()
            if not cleaned_admin_key or cleaned_admin_key == _PLACEHOLDER_ADMIN_KEY:
                raise ValueError(
                    "ADMIN_KEY must be set to a non-placeholder value in production"
                )
            cleaned_secret = self.token_secret.strip()
            if (
                not cleaned_secret
                or cleaned_secret == _PLACEHOLDER_TOKEN_SECRET
                or len(cleaned_secret) < 32
            ):
                raise ValueError(
                    "TOKEN_SECRET must be set to a non-placeholder value of at least 32 characters in production"
                )
        return self

    @property
    def allowed_origins(self) -> list[str]:
        """Return parsed, deduplicated CORS origin strings."""
        seen: set[str] = set()
        origins: list[str] = []
        for raw in self.cors_origins.split(","):
            origin = raw.strip().rstrip("/")
            if origin and origin not in seen:
                seen.add(origin)
                origins.append(origin)
        return origins

    @property
    def roster_sizes(self) -> dict[str, int]:
        """Parse and validate batch-keyed official roster sizes from ROSTER_SIZES_JSON."""
        raw = self.roster_sizes_json.strip()
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError("ROSTER_SIZES_JSON must be valid JSON") from exc
        if not isinstance(parsed, dict):
            raise ValueError("ROSTER_SIZES_JSON must be a JSON object keyed by batch")

        validated: dict[str, int] = {}
        for batch_key, size in parsed.items():
            if not isinstance(batch_key, str) or not batch_key.strip():
                raise ValueError("ROSTER_SIZES_JSON keys must be non-empty batch strings")
            if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
                raise ValueError(
                    f"ROSTER_SIZES_JSON value for batch '{batch_key}' must be a positive integer"
                )
            validated[batch_key.strip()] = size
        return validated


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
