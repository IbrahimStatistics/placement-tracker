"""Shared text normalization and query-parameter cleaning helpers."""

from __future__ import annotations

_NULL_LITERAL_TOKENS = frozenset({"not found"})


def normalize_whitespace(value: str | None) -> str | None:
    """Collapse consecutive whitespace and return None for empty strings."""
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned if cleaned else None


def normalize_nullable_source_field(value: str | None) -> str | None:
    """Collapse whitespace and map blanks or literal 'Not found' to None."""
    cleaned = normalize_whitespace(value)
    if cleaned is None:
        return None
    if cleaned.lower() in _NULL_LITERAL_TOKENS:
        return None
    return cleaned


def normalize_enrollment_no(value: str | None) -> str | None:
    """Preserve string enrollment numbers (with leading zeros), mapping blanks/'Not found' to None."""
    if value is None:
        return None
    trimmed = value.strip()
    if not trimmed or trimmed.lower() in _NULL_LITERAL_TOKENS:
        return None
    return trimmed


def normalize_branch(value: str | None) -> str | None:
    """Normalize branch text, mapping blanks or literal 'Not found' to None."""
    return normalize_nullable_source_field(value)


def normalize_batch(value: str | None) -> str | None:
    """Normalize batch text, mapping blanks or literal 'Not found' to None."""
    return normalize_nullable_source_field(value)


def normalize_optional_filter(value: str | None) -> str | None:
    """Normalize an optional query filter string, converting blanks to None."""
    return normalize_whitespace(value)


def escape_ilike(value: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters using backslash."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
