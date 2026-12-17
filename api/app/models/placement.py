"""SQLAlchemy ORM model for individual placement offer records."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Placement(Base):
    """Represents one individual placement offer record (not a deduplicated student)."""

    __tablename__ = "placements"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    enrollment_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    branch: Mapped[str | None] = mapped_column(String(100), nullable=True)
    batch: Mapped[str | None] = mapped_column(String(32), nullable=True)
    company: Mapped[str] = mapped_column(String(200), nullable=False)
    role: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # Original compensation text preserved verbatim alongside normalized LPA bounds & period.
    compensation_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    comp_min_lpa: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    comp_max_lpa: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    comp_period: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[str | None] = mapped_column(String(32), nullable=True)
    compensation_source: Mapped[str | None] = mapped_column(Text, nullable=True)
    offer_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    post_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    needs_check: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="ck_placements_name_nonempty"),
        CheckConstraint("btrim(company) <> ''", name="ck_placements_company_nonempty"),
        CheckConstraint(
            "enrollment_no IS NULL OR btrim(enrollment_no) <> ''",
            name="ck_placements_enrollment_nonempty",
        ),
        CheckConstraint(
            "comp_min_lpa IS NULL OR comp_min_lpa >= 0",
            name="ck_placements_comp_min_nonneg",
        ),
        CheckConstraint(
            "comp_max_lpa IS NULL OR comp_max_lpa >= 0",
            name="ck_placements_comp_max_nonneg",
        ),
        CheckConstraint(
            "comp_min_lpa IS NULL OR comp_max_lpa IS NULL OR comp_min_lpa <= comp_max_lpa",
            name="ck_placements_comp_bounds",
        ),
        CheckConstraint(
            "comp_period IS NULL OR comp_period IN ('annual', 'monthly', 'unknown')",
            name="ck_placements_comp_period",
        ),
        Index("ix_placements_enrollment_no", "enrollment_no"),
        Index("ix_placements_company", "company"),
        Index("ix_placements_batch", "batch"),
        Index("ix_placements_branch", "branch"),
        Index("ix_placements_post_date", "post_date"),
        Index("ix_placements_offer_type", "offer_type"),
        Index("ix_placements_comp_period", "comp_period"),
        Index("ix_placements_batch_branch", "batch", "branch"),
        Index("ix_placements_student_rep", "enrollment_no", post_date.desc(), id.desc()),
        Index("ix_placements_name_lower", text("lower(btrim(name))")),
        Index("ix_placements_company_lower", text("lower(btrim(company))")),
        Index("ix_placements_role_lower", text("lower(coalesce(btrim(role), ''))")),
        Index("ix_placements_comp_max_lpa", "comp_max_lpa"),
        Index("ix_placements_needs_check", "needs_check"),
        Index("ix_placements_updated_at", "updated_at"),
    )
