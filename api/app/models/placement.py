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
    # Normalized numeric compensation expressed in LPA (Lakhs Per Annum).
    expected_compensation: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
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

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="ck_placements_name_nonempty"),
        CheckConstraint("btrim(company) <> ''", name="ck_placements_company_nonempty"),
        CheckConstraint(
            "enrollment_no IS NULL OR btrim(enrollment_no) <> ''",
            name="ck_placements_enrollment_nonempty",
        ),
        CheckConstraint(
            "expected_compensation IS NULL OR expected_compensation >= 0",
            name="ck_placements_comp_nonneg",
        ),
        Index("ix_placements_enrollment_no", "enrollment_no"),
        Index("ix_placements_company", "company"),
        Index("ix_placements_batch", "batch"),
        Index("ix_placements_branch", "branch"),
        Index("ix_placements_post_date", "post_date"),
        Index("ix_placements_offer_type", "offer_type"),
        Index("ix_placements_batch_branch", "batch", "branch"),
        Index("ix_placements_student_rep", "enrollment_no", post_date.desc(), id.desc()),
    )
