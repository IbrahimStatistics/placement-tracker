"""Service for server-side company aggregation, filtering, sorting, and pagination."""

from __future__ import annotations

from sqlalchemy import distinct, func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.placement import (
    CompaniesListResponse,
    CompanyListItem,
    CompanySortField,
    SortDirection,
)
from app.services.normalization import escape_ilike, normalize_optional_filter
from app.services.student_identity import student_key_sql


def list_companies(
    db: Session,
    *,
    limit: int = 25,
    offset: int = 0,
    q: str | None = None,
    batch: str | None = None,
    sort: CompanySortField = CompanySortField.offers_count,
    direction: SortDirection = "desc",
) -> CompaniesListResponse:
    """Return paginated company aggregates computed strictly server-side in two queries."""
    clean_q = normalize_optional_filter(q)
    clean_batch = normalize_optional_filter(batch)

    filters = []
    if clean_batch is not None:
        filters.append(Placement.batch == clean_batch)
    if clean_q is not None:
        pattern = f"%{escape_ilike(clean_q)}%"
        filters.append(Placement.company.ilike(pattern, escape="\\"))

    # Query 1: exact count of matching companies before pagination.
    total = int(
        db.scalar(select(func.count(func.distinct(Placement.company))).where(*filters)) or 0
    )

    offers_col = func.count(Placement.id).label("offers_count")
    students_col = func.count(func.distinct(student_key_sql())).label("students_count")
    roles_col = func.count(func.distinct(Placement.role)).label("roles_count")
    latest_col = func.max(Placement.post_date).label("latest_post_date")
    batches_col = (
        func.array_agg(
            aggregate_order_by(distinct(Placement.batch), Placement.batch.desc())
        )
        .filter(Placement.batch.is_not(None))
        .label("batches")
    )

    sort_expressions = {
        CompanySortField.company: func.lower(func.btrim(Placement.company)),
        CompanySortField.offers_count: offers_col,
        CompanySortField.students_count: students_col,
        CompanySortField.latest_post_date: latest_col,
    }
    sort_expr = sort_expressions[sort]
    primary_order = (
        sort_expr.asc().nulls_last()
        if direction == "asc"
        else sort_expr.desc().nulls_last()
    )

    # Query 2: single paginated aggregate query using deterministic company ASC tiebreak.
    rows = db.execute(
        select(
            Placement.company,
            offers_col,
            students_col,
            roles_col,
            latest_col,
            batches_col,
        )
        .where(*filters)
        .group_by(Placement.company)
        .order_by(primary_order, Placement.company.asc())
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        CompanyListItem(
            company=row.company,
            offers_count=int(row.offers_count or 0),
            students_count=int(row.students_count or 0),
            roles_count=int(row.roles_count or 0),
            latest_post_date=row.latest_post_date,
            batches=[str(b) for b in (row.batches or ())],
        )
        for row in rows
    ]

    return CompaniesListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )
