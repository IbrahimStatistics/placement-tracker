"""Add updated_at column and missing admin filter/sort indexes to placements.

Revision ID: 0003_placement_updated_at
Revises: 0002_replace_expected_comp
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_placement_updated_at"
down_revision = "0002_replace_expected_comp"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "placements",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.execute(sa.text("UPDATE placements SET updated_at = created_at"))

    op.create_index(
        "ix_placements_name_lower",
        "placements",
        [sa.text("lower(btrim(name))")],
        unique=False,
    )
    op.create_index(
        "ix_placements_company_lower",
        "placements",
        [sa.text("lower(btrim(company))")],
        unique=False,
    )
    op.create_index(
        "ix_placements_role_lower",
        "placements",
        [sa.text("lower(coalesce(btrim(role), ''))")],
        unique=False,
    )
    op.create_index("ix_placements_comp_max_lpa", "placements", ["comp_max_lpa"], unique=False)
    op.create_index("ix_placements_needs_check", "placements", ["needs_check"], unique=False)
    op.create_index("ix_placements_updated_at", "placements", ["updated_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_placements_updated_at", table_name="placements")
    op.drop_index("ix_placements_needs_check", table_name="placements")
    op.drop_index("ix_placements_comp_max_lpa", table_name="placements")
    op.drop_index("ix_placements_role_lower", table_name="placements")
    op.drop_index("ix_placements_company_lower", table_name="placements")
    op.drop_index("ix_placements_name_lower", table_name="placements")
    op.drop_column("placements", "updated_at")
