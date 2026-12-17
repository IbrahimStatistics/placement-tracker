"""Service for retrieving deduplicated, sorted filter metadata."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.placement import MetaResponse
from app.services.normalization import normalize_nullable_source_field


def _distinct_values(db: Session, column) -> list[str]:
    rows = db.scalars(select(column).where(column.is_not(None)).distinct()).all()
    deduped: dict[str, str] = {}
    for raw in rows:
        cleaned = normalize_nullable_source_field(raw)
        if cleaned is not None:
            deduped.setdefault(cleaned, cleaned)
    return list(deduped.values())


def get_meta(db: Session) -> MetaResponse:
    """Return deduplicated, sorted metadata options for UI filters."""
    batches = sorted(_distinct_values(db, Placement.batch), reverse=True)
    branches = sorted(
        _distinct_values(db, Placement.branch),
        key=lambda val: (val.casefold(), val),
    )
    companies = sorted(
        _distinct_values(db, Placement.company),
        key=lambda val: (val.casefold(), val),
    )
    offer_types = sorted(
        _distinct_values(db, Placement.offer_type),
        key=lambda val: (val.casefold(), val),
    )
    return MetaResponse(
        batches=batches,
        branches=branches,
        companies=companies,
        offer_types=offer_types,
    )
