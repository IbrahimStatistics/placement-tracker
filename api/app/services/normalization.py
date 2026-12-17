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


def normalize_enrollment_digits(raw: str | None) -> tuple[str | None, str | None, str | None]:
    """Normalize Enrollment No under the 9-to-11-digit zero-padding policy.

    Returns ``(normalized_value, warning_message, error_message)``.
    - Blank / 'Not found' -> ``(None, None, None)``.
    - 11 ASCII digits -> preserved verbatim.
    - 9 or 10 ASCII digits -> left-padded with zeros to 11 digits with a warning.
    - Anything else (<9 or >11 digits or non-numeric text) -> returns an error message.
    """
    if raw is None:
        return (None, None, None)
    trimmed = raw.strip()
    if not trimmed or trimmed.lower() in _NULL_LITERAL_TOKENS:
        return (None, None, None)
    if not (trimmed.isascii() and trimmed.isdigit()):
        return (
            None,
            None,
            f"Invalid Enrollment No '{trimmed}': must be 9 to 11 digits or 'Not found'.",
        )
    if len(trimmed) == 11:
        return (trimmed, None, None)
    if len(trimmed) in (9, 10):
        padded = trimmed.zfill(11)
        return (
            padded,
            f"Left-padded Enrollment No '{trimmed}' to '{padded}'.",
            None,
        )
    return (
        None,
        None,
        f"Invalid Enrollment No '{trimmed}': expected 9 to 11 digits, got {len(trimmed)}.",
    )


def normalize_optional_filter(value: str | None) -> str | None:
    """Normalize an optional query filter string, converting blanks to None."""
    return normalize_whitespace(value)


def escape_ilike(value: str) -> str:
    """Escape SQL LIKE/ILIKE wildcard characters using backslash."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
