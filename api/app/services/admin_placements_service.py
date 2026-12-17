"""Admin placement list, partial update, and hard-delete service."""

from __future__ import annotations

from sqlalchemy import func, literal_column, or_, select
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.admin import (
    AdminPlacementItem,
    AdminPlacementSortField,
    AdminPlacementsListResponse,
    AdminSortDirection,
    PlacementUpdateRequest,
)
from app.services.compensation import parse_compensation
from app.services.normalization import escape_ilike, normalize_optional_filter
from app.services.student_identity import build_student_key


def _to_admin_item(row: Placement) -> AdminPlacementItem:
    return AdminPlacementItem(
        id=row.id,
        student_key=build_student_key(row.enrollment_no, row.name),
        enrollment_no=row.enrollment_no,
        name=row.name,
        branch=row.branch,
        batch=row.batch,
        company=row.company,
        role=row.role,
        compensation_raw=row.compensation_raw,
        comp_min_lpa=float(row.comp_min_lpa) if row.comp_min_lpa is not None else None,
        comp_max_lpa=float(row.comp_max_lpa) if row.comp_max_lpa is not None else None,
        comp_period=row.comp_period,
        confidence=row.confidence,
        compensation_source=row.compensation_source,
        offer_type=row.offer_type,
        post_date=row.post_date,
        needs_check=bool(row.needs_check),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def list_admin_placements(
    db: Session,
    *,
    limit: int = 25,
    offset: int = 0,
    q: str | None = None,
    batch: str | None = None,
    branch: str | None = None,
    company: str | None = None,
    needs_check: bool | None = None,
    sort: AdminPlacementSortField = AdminPlacementSortField.updated_at,
    direction: AdminSortDirection = AdminSortDirection.desc,
) -> AdminPlacementsListResponse:
    """Return one server-side paginated page of placement records with total matching count."""
    clean_q = normalize_optional_filter(q)
    clean_batch = normalize_optional_filter(batch)
    clean_branch = normalize_optional_filter(branch)
    clean_company = normalize_optional_filter(company)

    filters = []
    if clean_batch is not None:
        filters.append(Placement.batch == clean_batch)
    if clean_branch is not None:
        filters.append(Placement.branch == clean_branch)
    if clean_company is not None:
        filters.append(Placement.company == clean_company)
    if needs_check is not None:
        filters.append(Placement.needs_check.is_(needs_check))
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

    # Query 1: exact total count matching active filters before pagination
    total = int(db.scalar(select(func.count(Placement.id)).where(*filters)) or 0)

    # Sort map aligned with migration 0003 expression and column indexes
    sort_expressions = {
        AdminPlacementSortField.id: Placement.id,
        AdminPlacementSortField.name: func.lower(func.btrim(Placement.name)),
        AdminPlacementSortField.enrollment_no: Placement.enrollment_no,
        AdminPlacementSortField.branch: Placement.branch,
        AdminPlacementSortField.batch: Placement.batch,
        AdminPlacementSortField.company: func.lower(func.btrim(Placement.company)),
        AdminPlacementSortField.role: func.lower(
            func.coalesce(func.btrim(Placement.role), literal_column("''"))
        ),
        AdminPlacementSortField.post_date: Placement.post_date,
        AdminPlacementSortField.comp_max_lpa: Placement.comp_max_lpa,
        AdminPlacementSortField.needs_check: Placement.needs_check,
        AdminPlacementSortField.updated_at: Placement.updated_at,
    }
    sort_expr = sort_expressions[sort]
    primary_order = (
        sort_expr.asc().nulls_last()
        if direction == AdminSortDirection.asc
        else sort_expr.desc().nulls_last()
    )

    order_clauses = [primary_order]
    if sort != AdminPlacementSortField.id:
        order_clauses.append(Placement.id.desc())

    # Query 2: single page query using identical filter predicate
    rows = db.scalars(
        select(Placement)
        .where(*filters)
        .order_by(*order_clauses)
        .limit(limit)
        .offset(offset)
    ).all()

    return AdminPlacementsListResponse(
        items=[_to_admin_item(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def update_placement(
    db: Session,
    *,
    placement_id: int,
    payload: PlacementUpdateRequest,
) -> AdminPlacementItem | None:
    """Apply validated partial update and recompute derived compensation when raw text changes."""
    placement = db.get(Placement, placement_id)
    if placement is None:
        return None

    for field_name in payload.model_fields_set:
        if field_name == "compensation_raw":
            comp_min, comp_max, comp_period = parse_compensation(payload.compensation_raw)
            placement.compensation_raw = payload.compensation_raw
            placement.comp_min_lpa = comp_min
            placement.comp_max_lpa = comp_max
            placement.comp_period = comp_period
        else:
            setattr(placement, field_name, getattr(payload, field_name))

    placement.updated_at = func.now()
    db.commit()
    db.refresh(placement)
    return _to_admin_item(placement)


def delete_placement(db: Session, *, placement_id: int) -> bool:
    """Hard-delete a single placement row; return False when id does not exist."""
    placement = db.get(Placement, placement_id)
    if placement is None:
        return False
    db.delete(placement)
    db.commit()
    return True
