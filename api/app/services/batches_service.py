"""Service for computing per-batch offer, student, and placement-share summaries."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.placement import Placement
from app.schemas.placement import BatchesListResponse, BatchSummary
from app.services.normalization import normalize_optional_filter
from app.services.stats_service import resolve_roster_and_share
from app.services.student_identity import student_key_sql


def get_batches(
    db: Session,
    roster_sizes: dict[str, int],
    branch: str | None = None,
) -> BatchesListResponse:
    """Return offer counts, distinct student counts, and placement share per batch."""
    clean_branch = normalize_optional_filter(branch)
    student_key_expr = student_key_sql()

    filters = []
    if clean_branch is not None:
        filters.append(Placement.branch == clean_branch)

    rows = db.execute(
        select(
            Placement.batch,
            func.count(Placement.id).label("offers"),
            func.count(func.distinct(student_key_expr)).label("students"),
        )
        .where(*filters)
        .group_by(Placement.batch)
        .order_by(Placement.batch.desc().nulls_last())
    ).all()

    items: list[BatchSummary] = []
    for row in rows:
        students_count = int(row.students or 0)
        roster_size, share_pct, share_available = resolve_roster_and_share(
            db,
            roster_sizes,
            students_count,
            row.batch,
            clean_branch,
            allow_unfiltered_sum=False,
            expose_batch_roster_on_branch=True,
        )
        items.append(
            BatchSummary(
                batch=row.batch,
                offers=int(row.offers or 0),
                students=students_count,
                roster_size=roster_size,
                placement_share_percentage=share_pct,
                placement_share_available=share_available,
            )
        )

    return BatchesListResponse(items=items)
