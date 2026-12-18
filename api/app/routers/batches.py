"""Public per-batch placement breakdown endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database import get_db
from app.schemas.placement import BatchesListResponse
from app.services.batches_service import get_batches

router = APIRouter(prefix="/api", tags=["batches"])


@router.get("/batches", response_model=BatchesListResponse, summary="Get per-batch placement metrics")
def read_batches(
    branch: str | None = Query(default=None, max_length=100, description="Filter by academic branch"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BatchesListResponse:
    """Return offer counts, distinct student counts, and placement share per batch."""
    return get_batches(
        db=db,
        roster_sizes=settings.roster_sizes,
        branch=branch,
    )
