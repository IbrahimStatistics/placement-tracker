"""Create placements table with constraints and indexes.

Revision ID: 0001_create_placements
Revises:
Create Date: 2026-12-17
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001_create_placements"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "placements",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("enrollment_no", sa.String(length=64), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("branch", sa.String(length=100), nullable=True),
        sa.Column("batch", sa.String(length=32), nullable=True),
        sa.Column("company", sa.String(length=200), nullable=False),
        sa.Column("role", sa.String(length=200), nullable=True),
        sa.Column("expected_compensation", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("confidence", sa.String(length=32), nullable=True),
        sa.Column("compensation_source", sa.Text(), nullable=True),
        sa.Column("offer_type", sa.String(length=64), nullable=True),
        sa.Column("post_date", sa.Date(), nullable=True),
        sa.Column("needs_check", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_placements_name_nonempty"),
        sa.CheckConstraint("btrim(company) <> ''", name="ck_placements_company_nonempty"),
        sa.CheckConstraint(
            "enrollment_no IS NULL OR btrim(enrollment_no) <> ''",
            name="ck_placements_enrollment_nonempty",
        ),
        sa.CheckConstraint(
            "expected_compensation IS NULL OR expected_compensation >= 0",
            name="ck_placements_comp_nonneg",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_placements_batch", "placements", ["batch"], unique=False)
    op.create_index("ix_placements_batch_branch", "placements", ["batch", "branch"], unique=False)
    op.create_index("ix_placements_branch", "placements", ["branch"], unique=False)
    op.create_index("ix_placements_company", "placements", ["company"], unique=False)
    op.create_index("ix_placements_enrollment_no", "placements", ["enrollment_no"], unique=False)
    op.create_index("ix_placements_offer_type", "placements", ["offer_type"], unique=False)
    op.create_index("ix_placements_post_date", "placements", ["post_date"], unique=False)
    op.create_index(
        "ix_placements_student_rep",
        "placements",
        ["enrollment_no", sa.literal_column("post_date DESC"), sa.literal_column("id DESC")],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_placements_student_rep", table_name="placements")
    op.drop_index("ix_placements_post_date", table_name="placements")
    op.drop_index("ix_placements_offer_type", table_name="placements")
    op.drop_index("ix_placements_enrollment_no", table_name="placements")
    op.drop_index("ix_placements_company", table_name="placements")
    op.drop_index("ix_placements_branch", table_name="placements")
    op.drop_index("ix_placements_batch_branch", table_name="placements")
    op.drop_index("ix_placements_batch", table_name="placements")
    op.drop_table("placements")
