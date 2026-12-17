"""Service for server-side student grouping, filtering, sorting, pagination, and detail lookup."""

from __future__ import annotations

from sqlalchemy import func, literal, or_, select
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.placement import (
    PlacementOfferItem,
    SortDirection,
    SortField,
    StudentDetailResponse,
    StudentRow,
    StudentsListResponse,
)
from app.services.normalization import escape_ilike, normalize_optional_filter
from app.services.student_identity import (
    ASCII_WHITESPACE,
    build_student_key,
    normalized_student_name_sql,
    parse_student_key,
    student_key_sql,
)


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
    """Return one row per student using the composite student identity key."""
    clean_q = normalize_optional_filter(q)
    clean_batch = normalize_optional_filter(batch)
    clean_branch = normalize_optional_filter(branch)
    clean_company = normalize_optional_filter(company)
    clean_offer_type = normalize_optional_filter(offer_type)

    student_key_expr = student_key_sql()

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

    # Rank matching offers per composite student_key deterministically: latest post_date, then id.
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
            student_key_expr.label("student_key"),
            Placement.enrollment_no.label("enrollment_no"),
            Placement.name.label("name"),
            Placement.branch.label("branch"),
            Placement.batch.label("batch"),
            Placement.company.label("company"),
            Placement.role.label("role"),
            Placement.compensation_raw.label("compensation_raw"),
            Placement.comp_min_lpa.label("comp_min_lpa"),
            Placement.comp_max_lpa.label("comp_max_lpa"),
            Placement.comp_period.label("comp_period"),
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
            filtered_ranked_cte.c.student_key,
            filtered_ranked_cte.c.enrollment_no,
            filtered_ranked_cte.c.name,
            filtered_ranked_cte.c.branch,
            filtered_ranked_cte.c.batch,
            filtered_ranked_cte.c.company,
            filtered_ranked_cte.c.role,
            filtered_ranked_cte.c.compensation_raw,
            filtered_ranked_cte.c.comp_min_lpa,
            filtered_ranked_cte.c.comp_max_lpa,
            filtered_ranked_cte.c.comp_period,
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
        "name": normalized_student_name_sql(representatives_cte.c.name),
        "branch": func.lower(representatives_cte.c.branch),
        "company": func.lower(representatives_cte.c.company),
        "role": func.lower(representatives_cte.c.role),
    }
    direct_cols = {
        "enrollment_no": representatives_cte.c.enrollment_no,
        "batch": representatives_cte.c.batch,
        "comp_min_lpa": representatives_cte.c.comp_min_lpa,
        "comp_max_lpa": representatives_cte.c.comp_max_lpa,
        "package": (representatives_cte.c.comp_min_lpa + representatives_cte.c.comp_max_lpa)
        / literal(2),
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
            representatives_cte.c.student_key.asc(),
            representatives_cte.c.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    ).all()

    items = [
        StudentRow(
            student_key=row.student_key,
            enrollment_no=row.enrollment_no,
            name=row.name.strip(ASCII_WHITESPACE),
            branch=row.branch,
            batch=row.batch,
            company=row.company,
            role=row.role,
            compensation_raw=row.compensation_raw,
            comp_min_lpa=float(row.comp_min_lpa) if row.comp_min_lpa is not None else None,
            comp_max_lpa=float(row.comp_max_lpa) if row.comp_max_lpa is not None else None,
            comp_period=row.comp_period,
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


def get_student_detail(db: Session, student_key: str) -> StudentDetailResponse | None:
    """Return a single student's summary and all placement offers using the composite key."""
    parsed = parse_student_key(student_key)
    if parsed is None:
        return None

    kind, value = parsed
    if kind == "enr":
        predicate = Placement.enrollment_no == value
    else:
        predicate = (Placement.enrollment_no.is_(None)) & (
            normalized_student_name_sql(Placement.name) == value
        )

    rows = db.scalars(
        select(Placement)
        .where(predicate)
        .order_by(Placement.post_date.desc().nulls_last(), Placement.id.desc())
    ).all()

    if not rows:
        return None

    rep = rows[0]
    branch = next((r.branch for r in rows if r.branch is not None), None)
    batch = next((r.batch for r in rows if r.batch is not None), None)

    offers = [
        PlacementOfferItem(
            id=item.id,
            enrollment_no=item.enrollment_no,
            name=item.name,
            branch=item.branch,
            batch=item.batch,
            company=item.company,
            role=item.role,
            compensation_raw=item.compensation_raw,
            comp_min_lpa=float(item.comp_min_lpa) if item.comp_min_lpa is not None else None,
            comp_max_lpa=float(item.comp_max_lpa) if item.comp_max_lpa is not None else None,
            comp_period=item.comp_period,
            confidence=item.confidence,
            compensation_source=item.compensation_source,
            offer_type=item.offer_type,
            post_date=item.post_date,
            needs_check=item.needs_check,
            created_at=item.created_at,
        )
        for item in rows
    ]

    return StudentDetailResponse(
        student_key=build_student_key(rep.enrollment_no, rep.name),
        enrollment_no=rep.enrollment_no,
        name=rep.name.strip(ASCII_WHITESPACE),
        branch=branch,
        batch=batch,
        total_offers=len(offers),
        offers=offers,
    )
