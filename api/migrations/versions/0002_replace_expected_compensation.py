"""Replace expected_compensation with raw, min/max LPA, and period columns.

Revision ID: 0002_replace_expected_comp
Revises: 0001_create_placements
Create Date: 2026-12-17
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0002_replace_expected_comp"
down_revision = "0001_create_placements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_placements_comp_nonneg", "placements", type_="check")

    op.add_column("placements", sa.Column("compensation_raw", sa.Text(), nullable=True))
    op.add_column(
        "placements",
        sa.Column("comp_min_lpa", sa.Numeric(precision=10, scale=2), nullable=True),
    )
    op.add_column(
        "placements",
        sa.Column("comp_max_lpa", sa.Numeric(precision=10, scale=2), nullable=True),
    )
    op.add_column("placements", sa.Column("comp_period", sa.Text(), nullable=True))

    # Preserve legacy numeric values without fabricating raw text or guessing original period.
    # Flag migrated numeric records so they are explicitly identified for verification.
    op.execute(
        sa.text(
            """
            UPDATE placements
            SET comp_min_lpa = expected_compensation,
                comp_max_lpa = expected_compensation,
                comp_period = 'unknown',
                needs_check = true
            WHERE expected_compensation IS NOT NULL
            """
        )
    )

    op.drop_column("placements", "expected_compensation")

    op.create_check_constraint(
        "ck_placements_comp_min_nonneg",
        "placements",
        "comp_min_lpa IS NULL OR comp_min_lpa >= 0",
    )
    op.create_check_constraint(
        "ck_placements_comp_max_nonneg",
        "placements",
        "comp_max_lpa IS NULL OR comp_max_lpa >= 0",
    )
    op.create_check_constraint(
        "ck_placements_comp_bounds",
        "placements",
        "comp_min_lpa IS NULL OR comp_max_lpa IS NULL OR comp_min_lpa <= comp_max_lpa",
    )
    op.create_check_constraint(
        "ck_placements_comp_period",
        "placements",
        "comp_period IS NULL OR comp_period IN ('annual', 'monthly', 'unknown')",
    )
    op.create_index("ix_placements_comp_period", "placements", ["comp_period"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_placements_comp_period", table_name="placements")
    op.drop_constraint("ck_placements_comp_period", "placements", type_="check")
    op.drop_constraint("ck_placements_comp_bounds", "placements", type_="check")
    op.drop_constraint("ck_placements_comp_max_nonneg", "placements", type_="check")
    op.drop_constraint("ck_placements_comp_min_nonneg", "placements", type_="check")

    op.add_column(
        "placements",
        sa.Column("expected_compensation", sa.Numeric(precision=10, scale=2), nullable=True),
    )

    op.execute(
        sa.text(
            """
            UPDATE placements
            SET expected_compensation = CASE
                WHEN comp_min_lpa IS NOT NULL AND comp_max_lpa IS NOT NULL
                    THEN ROUND((comp_min_lpa + comp_max_lpa) / 2.0, 2)
                ELSE COALESCE(comp_min_lpa, comp_max_lpa)
            END
            WHERE comp_min_lpa IS NOT NULL OR comp_max_lpa IS NOT NULL
            """
        )
    )

    op.drop_column("placements", "comp_period")
    op.drop_column("placements", "comp_max_lpa")
    op.drop_column("placements", "comp_min_lpa")
    op.drop_column("placements", "compensation_raw")

    op.create_check_constraint(
        "ck_placements_comp_nonneg",
        "placements",
        "expected_compensation IS NULL OR expected_compensation >= 0",
    )
