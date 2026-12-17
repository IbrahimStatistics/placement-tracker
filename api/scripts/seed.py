"""Seed local PostgreSQL database with clearly identified synthetic sample data."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import func, select

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.database import SessionLocal  # noqa: E402
from app.models.placement import Placement  # noqa: E402
from app.services.compensation import parse_compensation  # noqa: E402
from app.services.normalization import (  # noqa: E402
    normalize_batch,
    normalize_branch,
    normalize_enrollment_no,
)


def _build_sample_row(**fields) -> dict:
    raw = fields.get("compensation_raw")
    comp_min, comp_max, comp_period = parse_compensation(raw)
    return {
        **fields,
        "enrollment_no": normalize_enrollment_no(fields.get("enrollment_no")),
        "branch": normalize_branch(fields.get("branch")),
        "batch": normalize_batch(fields.get("batch")),
        "comp_min_lpa": comp_min,
        "comp_max_lpa": comp_max,
        "comp_period": comp_period,
    }


SAMPLE_PLACEMENTS: list[dict] = [
    # Batch 2023-27 — single & multi-offer students (leading zeros preserved as strings)
    _build_sample_row(
        enrollment_no="00199900001",
        name="Sample Student Aarav Mehta",
        branch="AI-ML",
        batch="2023-27",
        company="SampleCloud Systems",
        role="Software Engineer",
        compensation_raw="9.5 LPA",
        confidence="High",
        compensation_source="Sample Campus Notice 2026",
        offer_type="Full-Time",
        post_date=date(2026, 12, 12),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00199900001",
        name="Sample Student Aarav Mehta",
        branch="AI-ML",
        batch="2023-27",
        company="SampleData Labs",
        role="Data Analyst Intern",
        compensation_raw="25K / month",
        confidence="High",
        compensation_source="Sample Stipend Notice",
        offer_type="Internship",
        post_date=date(2026, 11, 10),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00299900002",
        name="Sample Student Diya Sharma",
        branch="AI-DS",
        batch="2023-27",
        company="SampleCore Analytics",
        role="AI Analyst",
        compensation_raw="6.5 - 8.0 LPA",
        confidence="Medium-High",
        compensation_source="Sample Drive Notice",
        offer_type="Full-Time",
        post_date=date(2026, 12, 5),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00299900002",
        name="Sample Student Diya Sharma",
        branch="AI-DS",
        batch="2023-27",
        company="SampleFin Tech",
        role="SWE Data Science",
        compensation_raw="8 LPA",
        confidence="High",
        compensation_source="Sample Campus Notice 2026",
        offer_type="Full-Time",
        post_date=date(2026, 12, 5),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00299900002",
        name="Sample Student Diya Sharma",
        branch="AI-DS",
        batch="2023-27",
        company="SampleRobotics Works",
        role="Trainee Engineer",
        compensation_raw="4.25 - 5.75 LPA",
        confidence="Medium",
        compensation_source="Sample Drive Band",
        offer_type="Intern + FTE",
        post_date=date(2026, 10, 20),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00399900003",
        name="Sample Student Rohan Verma",
        branch="IIoT",
        batch="2023-27",
        company="SampleEdge Sensors",
        role="Embedded Testing Engineer",
        compensation_raw="5.5 LPA",
        confidence="High",
        compensation_source="Sample Placement Report",
        offer_type="Full-Time",
        post_date=date(2026, 12, 1),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00499900004",
        name="Sample Student Ananya Iyer",
        branch="A&R",
        batch="2023-27",
        company="SampleRobotics Works",
        role="Robotics Programmer",
        compensation_raw="6 LPA",
        confidence="High",
        compensation_source="Sample Placement Report",
        offer_type="Full-Time",
        post_date=date(2026, 11, 25),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00599900005",
        name="Sample Student Kabir Nair",
        branch="AI-ML",
        batch="2023-27",
        company="SampleCloud Systems",
        role="SDE-1",
        compensation_raw="24 LPA",
        confidence="Low",
        compensation_source="Sample Unverified Estimate",
        offer_type="Full-Time",
        post_date=date(2026, 12, 14),
        needs_check=True,  # Intentionally flagged to verify stats exclusion
    ),
    # Student without enrollment_no holding 2 offers (tests normalized name fallback grouping)
    _build_sample_row(
        enrollment_no=None,
        name="Sample Fallback Student",
        branch="IIoT",
        batch="2023-27",
        company="SampleEdge Sensors",
        role=None,
        compensation_raw="Not found",
        confidence="None",
        compensation_source="-",
        offer_type=None,
        post_date=date(2026, 12, 15),
        needs_check=True,
    ),
    _build_sample_row(
        enrollment_no=None,
        name="  SAMPLE FALLBACK STUDENT  ",
        branch="IIoT",
        batch="2023-27",
        company="SampleMedia Tech",
        role="Marketing Intern",
        compensation_raw="10K - 20K / month",
        confidence="Low",
        compensation_source="Sample Stipend Range",
        offer_type="Internship",
        post_date=date(2026, 12, 16),
        needs_check=True,
    ),
    # Batch 2022-26
    _build_sample_row(
        enrollment_no="00699900006",
        name="Sample Student Sneha Kapoor",
        branch="AI-DS",
        batch="2022-26",
        company="SampleCore Analytics",
        role="Business Analyst",
        compensation_raw="6.5 LPA",
        confidence="High",
        compensation_source="Sample Placement Report",
        offer_type="Full-Time",
        post_date=date(2026, 3, 18),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00799900007",
        name="Sample Student Vikram Rao",
        branch="A&R",
        batch="2022-26",
        company="SampleAuto Drives",
        role="Mechatronics Trainee",
        compensation_raw="4.8 LPA",
        confidence="Medium-High",
        compensation_source="Sample Placement Report",
        offer_type="Intern + FTE",
        post_date=date(2026, 2, 11),
        needs_check=False,
    ),
    # Batch 2021-25
    _build_sample_row(
        enrollment_no="00899900008",
        name="Sample Student Neha Joshi",
        branch="AI-ML",
        batch="2021-25",
        company="SampleFin Tech",
        role="System Engineer",
        compensation_raw="4.2 LPA",
        confidence="High",
        compensation_source="Sample Archive 2025",
        offer_type="Full-Time",
        post_date=date(2025, 1, 18),
        needs_check=False,
    ),
    _build_sample_row(
        enrollment_no="00899900008",
        name="Sample Student Neha Joshi",
        branch="AI-ML",
        batch="2021-25",
        company="SampleCloud Systems",
        role="Digital Specialist Engineer",
        compensation_raw="6.25 LPA",
        confidence="High",
        compensation_source="Sample Archive 2025",
        offer_type="Full-Time",
        post_date=date(2025, 4, 12),
        needs_check=False,
    ),
]


def seed_database(reset: bool = False) -> int:
    """Insert synthetic sample placement rows into the configured database."""
    with SessionLocal() as db:
        existing_count = int(db.scalar(select(func.count(Placement.id))) or 0)
        if existing_count > 0:
            if not reset:
                print(
                    f"Skipping seed: placements table already contains {existing_count} rows. "
                    "Pass --reset to replace with fresh sample data."
                )
                return 0
            db.query(Placement).delete()

        for row in SAMPLE_PLACEMENTS:
            db.add(Placement(**row))
        db.commit()
        print(f"Seeded {len(SAMPLE_PLACEMENTS)} synthetic sample placement rows.")
        return len(SAMPLE_PLACEMENTS)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed local database with synthetic sample placement records."
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete existing rows before inserting sample data.",
    )
    args = parser.parse_args()
    seed_database(reset=args.reset)


if __name__ == "__main__":
    main()
