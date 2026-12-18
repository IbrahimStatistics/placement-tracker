"""Public recruiting companies listing endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.placement import (
    CompaniesListResponse,
    CompanySortField,
    SortDirection,
)
from app.services.companies_service import list_companies

router = APIRouter(prefix="/api", tags=["companies"])


@router.get(
    "/companies",
    response_model=CompaniesListResponse,
    summary="List recruiting companies with server-side aggregation, sorting, and pagination",
)
def read_companies(
    limit: int = Query(default=25, ge=1, le=100, description="Page size (1-100)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    q: str | None = Query(default=None, max_length=120, description="Search company name"),
    batch: str | None = Query(default=None, max_length=32, description="Filter by graduation batch"),
    sort: CompanySortField = Query(
        default=CompanySortField.offers_count,
        description="Whitelisted sort column",
    ),
    dir: SortDirection = Query(default="desc", description="Sort direction (asc or desc)"),
    db: Session = Depends(get_db),
) -> CompaniesListResponse:
    """Return paginated company metrics and distinct hiring batches."""
    return list_companies(
        db=db,
        limit=limit,
        offset=offset,
        q=q,
        batch=batch,
        sort=sort,
        direction=dir,
    )
