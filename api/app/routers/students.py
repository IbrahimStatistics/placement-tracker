"""Public grouped students listing and student detail endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.placement import (
    SortDirection,
    SortField,
    StudentDetailResponse,
    StudentsListResponse,
)
from app.services.students_service import get_student_detail, list_students

router = APIRouter(prefix="/api", tags=["students"])


@router.get(
    "/students",
    response_model=StudentsListResponse,
    summary="List placed students with server-side filtering, sorting, and pagination",
)
def read_students(
    limit: int = Query(default=25, ge=1, le=100, description="Page size (1-100)"),
    offset: int = Query(default=0, ge=0, description="Pagination offset"),
    q: str | None = Query(
        default=None,
        max_length=120,
        description="Search across name, enrollment_no, company, and role",
    ),
    batch: str | None = Query(default=None, max_length=32, description="Filter by graduation batch"),
    branch: str | None = Query(default=None, max_length=100, description="Filter by academic branch"),
    company: str | None = Query(default=None, max_length=200, description="Filter by company"),
    offer_type: str | None = Query(default=None, max_length=64, description="Filter by offer type"),
    sort: SortField = Query(default="post_date", description="Whitelisted sort column"),
    dir: SortDirection = Query(default="desc", description="Sort direction (asc or desc)"),
    multi_only: bool = Query(
        default=False,
        description="Restrict results to students with more than one total offer",
    ),
    db: Session = Depends(get_db),
) -> StudentsListResponse:
    """Return one row per matching student along with their composite key and total offer count."""
    return list_students(
        db=db,
        limit=limit,
        offset=offset,
        q=q,
        batch=batch,
        branch=branch,
        company=company,
        offer_type=offer_type,
        sort=sort,
        direction=dir,
        multi_only=multi_only,
    )


@router.get(
    "/student",
    response_model=StudentDetailResponse,
    summary="Get student profile and complete offer history by composite student key",
)
def read_student_detail(
    key: str = Query(
        ...,
        description="URL-encoded composite student key (enr:<enrollment_no> or name:<normalized_name>)",
    ),
    db: Session = Depends(get_db),
) -> StudentDetailResponse:
    """Return a single student and all associated placement offers ordered by post_date descending."""
    detail = get_student_detail(db=db, student_key=key)
    if detail is None:
        raise HTTPException(status_code=404, detail="Student not found")
    return detail
