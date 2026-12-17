"""Service for server-side student grouping, filtering, sorting, and pagination."""

from __future__ import annotations

from sqlalchemy import String, case, cast, func, literal, or_, select
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.placement import SortDirection, SortField, StudentRow, StudentsListResponse
from app.services.normalization import escape_ilike, normalize_optional_filter


def list_students(
    db: Session,
    *,
    limit: int = 25,
    offset: int = 0,
    q: str | None = None,
    batch: str | None = None,
    branch: str | None = None,
    company: str | None = None,
    offer_type: str | None = None,
    sort: SortField = "post_date",
    direction: SortDirection = "desc",
    multi_only: bool = False,
) -> StudentsListResponse:
    """Return one row per student with deterministic representative offer selection."""
    clean_q = normalize_optional_filter(q)
    clean_batch = normalize_optional_filter(batch)
    clean_branch = normalize_optional_filter(branch)
    clean_company = normalize_optional_filter(company)
    clean_offer_type = normalize_optional_filter(offer_type)

    # Disjoint student grouping key: canonical enrollment_no when present, or unique row key when null
    # so rows with missing enrollment numbers are never collapsed into one synthetic student.
    student_key_expr = case(
        (Placement.enrollment_no.is_not(None), literal("enr:") + Placement.enrollment_no),
        else_=literal("id:") + cast(Placement.id, String),
    )

    # Compute total offers per student across ALL records before applying offer-level filters.
    total_counts_cte = (
        select(
            student_key_expr.label("student_key"),
            func.count(Placement.id).label("total_offers"),
        )
        .group_by(student_key_expr)
        .cte("total_counts")
    )

    filters = []
    if clean_batch is not None:
        filters.append(Placement.batch == clean_batch)
    if clean_branch is not None:
        filters.append(Placement.branch == clean_branch)
    if clean_company is not None:
        filters.append(Placement.company == clean_company)
    if clean_offer_type is not None:
        filters.append(Placement.offer_type == clean_offer_type)
    if clean_q is not None:
        pattern = f"%{escape_ilike(clean_q)}%"
        filters.append(
            or_(
                Placement.name.ilike(pattern, escape="\\"),
                Placement.enrollment_no.ilike(pattern, escape="\\"),
                Placement.company.ilike(pattern, escape="\\"),
                Placement.role.ilike(pattern, escape="\\"),
            )
        )
    if multi_only:
        filters.append(total_counts_cte.c.total_offers > 1)

    # Rank matching offers per student deterministically: latest post_date first, then highest id.
    rn_expr = (
        func.row_number()
        .over(
            partition_by=student_key_expr,
            order_by=[Placement.post_date.desc().nulls_last(), Placement.id.desc()],
        )
        .label("rn")
    )

    filtered_ranked_cte = (
        select(
            Placement.id.label("id"),
            Placement.enrollment_no.label("enrollment_no"),
            Placement.name.label("name"),
            Placement.branch.label("branch"),
            Placement.batch.label("batch"),
            Placement.company.label("company"),
            Placement.role.label("role"),
            Placement.expected_compensation.label("expected_compensation"),
            Placement.confidence.label("confidence"),
            Placement.offer_type.label("offer_type"),
            Placement.post_date.label("post_date"),
            Placement.needs_check.label("needs_check"),
            total_counts_cte.c.total_offers.label("total_offers"),
            rn_expr,
        )
        .join(total_counts_cte, student_key_expr == total_counts_cte.c.student_key)
        .where(*filters)
        .cte("filtered_ranked")
    )

    representatives_cte = (
        select(
            filtered_ranked_cte.c.id,
            filtered_ranked_cte.c.enrollment_no,
            filtered_ranked_cte.c.name,
            filtered_ranked_cte.c.branch,
            filtered_ranked_cte.c.batch,
            filtered_ranked_cte.c.company,
            filtered_ranked_cte.c.role,
            filtered_ranked_cte.c.expected_compensation,
            filtered_ranked_cte.c.confidence,
            filtered_ranked_cte.c.offer_type,
            filtered_ranked_cte.c.post_date,
            filtered_ranked_cte.c.needs_check,
            filtered_ranked_cte.c.total_offers,
        )
        .where(filtered_ranked_cte.c.rn == 1)
        .cte("representatives")
    )

    total = int(db.scalar(select(func.count()).select_from(representatives_cte)) or 0)

    case_insensitive_cols = {
        "name": func.lower(representatives_cte.c.name),
        "branch": func.lower(representatives_cte.c.branch),
        "company": func.lower(representatives_cte.c.company),
        "role": func.lower(representatives_cte.c.role),
    }
    direct_cols = {
        "enrollment_no": representatives_cte.c.enrollment_no,
        "batch": representatives_cte.c.batch,
        "expected_compensation": representatives_cte.c.expected_compensation,
        "post_date": representatives_cte.c.post_date,
        "offer_count": representatives_cte.c.total_offers,
    }
    sort_expr = case_insensitive_cols.get(sort)
    if sort_expr is None:
        sort_expr = direct_cols[sort]

    primary_order = (
        sort_expr.asc().nulls_last() if direction == "asc" else sort_expr.desc().nulls_last()
    )

    rows = db.execute(
        select(representatives_cte)
        .order_by(
            primary_order,
            representatives_cte.c.post_date.desc().nulls_last(),
            representatives_cte.c.enrollment_no.asc().nulls_last(),
            representatives_cte.c.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        StudentRow(
            enrollment_no=row.enrollment_no,
            name=row.name,
            branch=row.branch,
            batch=row.batch,
            company=row.company,
            role=row.role,
            expected_compensation=(
                float(row.expected_compensation)
                if row.expected_compensation is not None
                else None
            ),
            confidence=row.confidence,
            offer_type=row.offer_type,
            post_date=row.post_date,
            needs_check=bool(row.needs_check),
            total_offers=int(row.total_offers),
            placement_id=int(row.id),
        )
        for row in rows
    ]

    return StudentsListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )
