"""Canonical composite student identity rules shared across all backend queries."""

from __future__ import annotations

from typing import Literal

from sqlalchemy import case, func, literal

from app.models.placement import Placement


def build_student_key(enrollment_no: str | None, name: str) -> str:
    """Compute the deterministic composite student identity key.

    Uses ``enr:<enrollment_no>`` when an enrollment number is present, and
    falls back to ``name:<lowercased trimmed name>`` when enrollment_no is NULL.
    """
    if enrollment_no is not None:
        return f"enr:{enrollment_no}"
    return f"name:{name.strip().lower()}"


def student_key_sql():
    """Return the SQLAlchemy expression matching ``build_student_key`` consistently in SQL."""
    return case(
        (Placement.enrollment_no.is_not(None), literal("enr:") + Placement.enrollment_no),
        else_=literal("name:") + func.lower(func.btrim(Placement.name)),
    )


def parse_student_key(raw_key: str) -> tuple[Literal["enr", "name"], str] | None:
    """Parse and normalize a composite student key lookup parameter."""
    if raw_key.startswith("enr:"):
        enrollment_no = raw_key[4:]
        if not enrollment_no.strip():
            return None
        return ("enr", enrollment_no)
    if raw_key.startswith("name:"):
        normalized_name = raw_key[5:].strip().lower()
        if not normalized_name:
            return None
        return ("name", normalized_name)
    return None
