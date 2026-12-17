"""Public aggregate statistics endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database import get_db
from app.schemas.placement import StatsResponse
from app.services.stats_service import get_stats

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats", response_model=StatsResponse, summary="Get placement overview statistics")
def read_stats(
    batch: str | None = Query(default=None, max_length=32, description="Filter by graduation batch"),
    branch: str | None = Query(default=None, max_length=100, description="Filter by academic branch"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StatsResponse:
    """Return headline counts, roster placement share, verified package metrics, company summaries, and recent placements."""
    return get_stats(
        db=db,
        roster_sizes=settings.roster_sizes,
        batch=batch,
        branch=branch,
        recent_limit=settings.recent_placements_limit,
    )
