"""Canonical composite student identity rules shared across all backend queries."""

from __future__ import annotations

from typing import Literal

from sqlalchemy import case, func, literal, literal_column

from app.models.placement import Placement

ASCII_WHITESPACE = " \t\n\r\f\v"

# Immutable PostgreSQL character-set expression matching ASCII_WHITESPACE (space, \t, \n, \r, \f, \v)
# without bind parameters so SELECT, GROUP BY, and PARTITION BY expressions stay identical.
_SQL_ASCII_WHITESPACE = literal_column(
    "chr(32) || chr(9) || chr(10) || chr(13) || chr(12) || chr(11)"
)


def normalize_student_name(name: str) -> str:
    """Trim the explicit ASCII whitespace set from both ends of name and lowercase."""
    return name.strip(ASCII_WHITESPACE).lower()


def normalized_student_name_sql(column=Placement.name):
    """Return the PostgreSQL expression equivalent to ``normalize_student_name``."""
    return func.lower(func.btrim(column, _SQL_ASCII_WHITESPACE))


def build_student_key(enrollment_no: str | None, name: str) -> str:
    """Compute the deterministic composite student identity key.

    Uses ``enr:<enrollment_no>`` when an enrollment number is present, and falls back
    to ``name:<lowercased ASCII-trimmed name>`` when enrollment_no is NULL.
    """
    if enrollment_no is not None:
        return f"enr:{enrollment_no}"
    return f"name:{normalize_student_name(name)}"


def student_key_sql():
    """Return the SQLAlchemy expression matching ``build_student_key`` consistently in SQL."""
    return case(
        (Placement.enrollment_no.is_not(None), literal("enr:") + Placement.enrollment_no),
        else_=literal("name:") + normalized_student_name_sql(Placement.name),
    )


def parse_student_key(raw_key: str) -> tuple[Literal["enr", "name"], str] | None:
    """Parse and normalize a composite student key lookup parameter."""
    if raw_key.startswith("enr:"):
        enrollment_no = raw_key[4:]
        if not enrollment_no.strip(ASCII_WHITESPACE):
            return None
        return ("enr", enrollment_no)
    if raw_key.startswith("name:"):
        normalized_name = normalize_student_name(raw_key[5:])
        if not normalized_name:
            return None
        return ("name", normalized_name)
    return None
