"""Shared text normalization and query-parameter cleaning helpers."""

from __future__ import annotations


def normalize_whitespace(value: str | None) -> str | None:
    """Collapse consecutive whitespace and return None for empty strings."""
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned if cleaned else None


def normalize_optional_filter(value: str | None) -> str | None:
    """Normalize an optional query filter string, converting blanks to None."""
    return normalize_whitespace(value)


def escape_ilike(value: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters using backslash."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
