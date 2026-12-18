"""Service for computing placement overview statistics and company summaries."""

from __future__ import annotations

from sqlalchemy import case, func, literal, select
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.placement import CompanySummary, RecentPlacementItem, StatsResponse
from app.services.normalization import normalize_optional_filter
from app.services.student_identity import build_student_key, student_key_sql


def _build_scope_filters(batch: str | None, branch: str | None) -> list:
    filters = []
    if batch is not None:
        filters.append(Placement.batch == batch)
    if branch is not None:
        filters.append(Placement.branch == branch)
    return filters


def _resolve_roster_size(
    db: Session,
    roster_sizes: dict[str, int],
    batch: str | None,
    branch: str | None,
) -> int | None:
    """Determine official roster size without fabricating or misapplying batch totals to branches.

    Because ROSTER_SIZES_JSON is keyed by graduation batch, filtering by a single branch
    cannot produce an accurate branch-level placement share and therefore returns None.
    When unfiltered across batches, every batch present in the table must have a configured
    roster size; otherwise None is returned to avoid a misleading partial percentage.
    """
    if branch is not None:
        return None
    if batch is not None:
        return roster_sizes.get(batch)

    active_batches = [
        row
        for row in db.scalars(
            select(Placement.batch).where(Placement.batch.is_not(None)).distinct()
        ).all()
        if row
    ]
    if not active_batches:
        return sum(roster_sizes.values()) if roster_sizes else None

    if all(b in roster_sizes for b in active_batches):
        return sum(roster_sizes[b] for b in active_batches)
    return None


def resolve_roster_and_share(
    db: Session,
    roster_sizes: dict[str, int],
    total_placed_students: int,
    batch: str | None,
    branch: str | None,
    *,
    allow_unfiltered_sum: bool = True,
    expose_batch_roster_on_branch: bool = False,
) -> tuple[int | None, float | None, bool]:
    """Compute roster size, rounded placement share percentage, and availability flag."""
    if batch is None and not allow_unfiltered_sum:
        roster_size = None
    else:
        roster_size = _resolve_roster_size(db, roster_sizes, batch, branch)

    if branch is not None and expose_batch_roster_on_branch:
        configured_roster = roster_sizes.get(batch) if batch is not None else None
        return configured_roster, None, False

    if roster_size is not None and roster_size > 0:
        return roster_size, round((total_placed_students / roster_size) * 100.0, 2), True
    return roster_size, None, False


def get_stats(
    db: Session,
    roster_sizes: dict[str, int],
    batch: str | None = None,
    branch: str | None = None,
    recent_limit: int = 10,
) -> StatsResponse:
    """Compute placement headline counts, package stats, company breakdowns, and recent offers."""
    clean_batch = normalize_optional_filter(batch)
    clean_branch = normalize_optional_filter(branch)
    filters = _build_scope_filters(clean_batch, clean_branch)
    student_key_expr = student_key_sql()

    # Headline offer, student, and company counts include all valid placement rows.
    # Student count uses the canonical composite student_key so NULL-enrollment rows are included.
    headline_row = db.execute(
        select(
            func.count(Placement.id).label("total_offers"),
            func.count(func.distinct(student_key_expr)).label("total_placed_students"),
            func.count(func.distinct(Placement.company)).label("total_companies"),
        ).where(*filters)
    ).one()

    total_offers = int(headline_row.total_offers or 0)
    total_placed_students = int(headline_row.total_placed_students or 0)
    total_companies = int(headline_row.total_companies or 0)

    # Multiple-offer count tracks distinct composite student keys with > 1 matching offer.
    multi_subq = (
        select(student_key_expr.label("student_key"))
        .where(*filters)
        .group_by(student_key_expr)
        .having(func.count(Placement.id) > 1)
        .subquery()
    )
    students_with_multiple_offers = int(
        db.scalar(select(func.count()).select_from(multi_subq)) or 0
    )

    # Verified annual package statistics:
    # - Restrict to comp_period = 'annual' (exclude monthly stipends and unknown period)
    # - Exclude unverified records (needs_check=True) and null numeric bounds
    # - Representative midpoint (comp_min_lpa + comp_max_lpa) / 2 for avg & median
    # - Upper bound comp_max_lpa for highest package
    pkg_filters = [
        *filters,
        Placement.comp_period == "annual",
        Placement.comp_min_lpa.is_not(None),
        Placement.comp_max_lpa.is_not(None),
        Placement.needs_check.is_(False),
    ]
    midpoint_expr = (Placement.comp_min_lpa + Placement.comp_max_lpa) / literal(2)
    pkg_row = db.execute(
        select(
            func.count(Placement.id).label("verified_count"),
            func.avg(midpoint_expr).label("avg_pkg"),
            func.percentile_cont(0.5).within_group(midpoint_expr).label("median_pkg"),
            func.max(Placement.comp_max_lpa).label("max_pkg"),
        ).where(*pkg_filters)
    ).one()

    verified_count = int(pkg_row.verified_count or 0)
    average_package = round(float(pkg_row.avg_pkg), 2) if pkg_row.avg_pkg is not None else None
    median_package = round(float(pkg_row.median_pkg), 2) if pkg_row.median_pkg is not None else None
    highest_package = round(float(pkg_row.max_pkg), 2) if pkg_row.max_pkg is not None else None

    roster_size, placement_share_percentage, placement_share_available = resolve_roster_and_share(
        db, roster_sizes, total_placed_students, clean_batch, clean_branch
    )

    # Company breakdown: offers, distinct students (via student_key), distinct roles, latest post_date.
    offers_count_col = func.count(Placement.id).label("offers_count")
    students_count_col = func.count(func.distinct(student_key_expr)).label("students_count")
    roles_count_col = func.count(
        func.distinct(case((Placement.role.is_not(None), Placement.role), else_=None))
    ).label("roles_count")
    latest_date_col = func.max(Placement.post_date).label("latest_post_date")

    company_rows = db.execute(
        select(
            Placement.company,
            offers_count_col,
            students_count_col,
            roles_count_col,
            latest_date_col,
        )
        .where(*filters)
        .group_by(Placement.company)
        .order_by(offers_count_col.desc(), students_count_col.desc(), Placement.company.asc())
    ).all()

    by_company = [
        CompanySummary(
            company=row.company,
            offers_count=int(row.offers_count),
            students_count=int(row.students_count),
            roles_count=int(row.roles_count),
            latest_post_date=row.latest_post_date,
        )
        for row in company_rows
    ]

    recent_rows = db.scalars(
        select(Placement)
        .where(*filters)
        .order_by(Placement.post_date.desc().nulls_last(), Placement.id.desc())
        .limit(recent_limit)
    ).all()

    recent_placements = [
        RecentPlacementItem(
            id=item.id,
            student_key=build_student_key(item.enrollment_no, item.name),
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
            offer_type=item.offer_type,
            post_date=item.post_date,
            needs_check=item.needs_check,
        )
        for item in recent_rows
    ]

    return StatsResponse(
        total_offers=total_offers,
        total_placed_students=total_placed_students,
        total_companies=total_companies,
        students_with_multiple_offers=students_with_multiple_offers,
        roster_size=roster_size,
        placement_share_percentage=placement_share_percentage,
        placement_share_available=placement_share_available,
        verified_compensation_count=verified_count,
        average_package=average_package,
        median_package=median_package,
        highest_package=highest_package,
        compensation_unit="LPA",
        by_company=by_company,
        recent_placements=recent_placements,
    )
