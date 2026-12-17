"""Seed local PostgreSQL database with clearly identified synthetic sample data."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select

API_DIR = Path(__file__).resolve().parents[1]
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.database import SessionLocal  # noqa: E402
from app.models.placement import Placement  # noqa: E402

SAMPLE_PLACEMENTS: list[dict] = [
    # Batch 2023-27 — single & multi-offer students (note leading zeros preserved as strings)
    {
        "enrollment_no": "00199900001",
        "name": "Sample Student Aarav Mehta",
        "branch": "AI-ML",
        "batch": "2023-27",
        "company": "SampleCloud Systems",
        "role": "Software Engineer",
        "expected_compensation": Decimal("9.50"),
        "confidence": "High",
        "compensation_source": "Sample Campus Notice 2026",
        "offer_type": "Full-Time",
        "post_date": date(2026, 12, 12),
        "needs_check": False,
    },
    {
        "enrollment_no": "00199900001",
        "name": "Sample Student Aarav Mehta",
        "branch": "AI-ML",
        "batch": "2023-27",
        "company": "SampleData Labs",
        "role": "Data Analyst Intern",
        "expected_compensation": Decimal("3.00"),
        "confidence": "High",
        "compensation_source": "Sample Stipend Notice (25K/month annualized)",
        "offer_type": "Internship",
        "post_date": date(2026, 11, 10),
        "needs_check": False,
    },
    {
        "enrollment_no": "00299900002",
        "name": "Sample Student Diya Sharma",
        "branch": "AI-DS",
        "batch": "2023-27",
        "company": "SampleCore Analytics",
        "role": "AI Analyst",
        "expected_compensation": Decimal("7.25"),
        "confidence": "Medium-High",
        "compensation_source": "Sample Drive Notice",
        "offer_type": "Full-Time",
        "post_date": date(2026, 12, 5),
        "needs_check": False,
    },
    {
        "enrollment_no": "00299900002",
        "name": "Sample Student Diya Sharma",
        "branch": "AI-DS",
        "batch": "2023-27",
        "company": "SampleFin Tech",
        "role": "SWE Data Science",
        "expected_compensation": Decimal("8.00"),
        "confidence": "High",
        "compensation_source": "Sample Campus Notice 2026",
        "offer_type": "Full-Time",
        "post_date": date(2026, 12, 5),
        "needs_check": False,
    },
    {
        "enrollment_no": "00299900002",
        "name": "Sample Student Diya Sharma",
        "branch": "AI-DS",
        "batch": "2023-27",
        "company": "SampleRobotics Works",
        "role": "Trainee Engineer",
        "expected_compensation": Decimal("4.50"),
        "confidence": "Medium",
        "compensation_source": "Sample Drive Range Midpoint",
        "offer_type": "Intern + FTE",
        "post_date": date(2026, 10, 20),
        "needs_check": False,
    },
    {
        "enrollment_no": "00399900003",
        "name": "Sample Student Rohan Verma",
        "branch": "IIoT",
        "batch": "2023-27",
        "company": "SampleEdge Sensors",
        "role": "Embedded Testing Engineer",
        "expected_compensation": Decimal("5.50"),
        "confidence": "High",
        "compensation_source": "Sample Placement Report",
        "offer_type": "Full-Time",
        "post_date": date(2026, 12, 1),
        "needs_check": False,
    },
    {
        "enrollment_no": "00499900004",
        "name": "Sample Student Ananya Iyer",
        "branch": "A&R",
        "batch": "2023-27",
        "company": "SampleRobotics Works",
        "role": "Robotics Programmer",
        "expected_compensation": Decimal("6.00"),
        "confidence": "High",
        "compensation_source": "Sample Placement Report",
        "offer_type": "Full-Time",
        "post_date": date(2026, 11, 25),
        "needs_check": False,
    },
    {
        "enrollment_no": "00599900005",
        "name": "Sample Student Kabir Nair",
        "branch": "AI-ML",
        "batch": "2023-27",
        "company": "SampleCloud Systems",
        "role": "SDE-1",
        "expected_compensation": Decimal("24.00"),
        "confidence": "Low",
        "compensation_source": "Sample Unverified Estimate",
        "offer_type": "Full-Time",
        "post_date": date(2026, 12, 14),
        "needs_check": True,  # Intentionally flagged to verify stats exclusion
    },
    {
        "enrollment_no": None,
        "name": "Sample Unverified Enrollment Student",
        "branch": "IIoT",
        "batch": "2023-27",
        "company": "SampleEdge Sensors",
        "role": None,
        "expected_compensation": None,
        "confidence": None,
        "compensation_source": None,
        "offer_type": None,
        "post_date": date(2026, 12, 15),
        "needs_check": True,
    },
    # Batch 2022-26
    {
        "enrollment_no": "00699900006",
        "name": "Sample Student Sneha Kapoor",
        "branch": "AI-DS",
        "batch": "2022-26",
        "company": "SampleCore Analytics",
        "role": "Business Analyst",
        "expected_compensation": Decimal("6.50"),
        "confidence": "High",
        "compensation_source": "Sample Placement Report",
        "offer_type": "Full-Time",
        "post_date": date(2026, 3, 18),
        "needs_check": False,
    },
    {
        "enrollment_no": "00799900007",
        "name": "Sample Student Vikram Rao",
        "branch": "A&R",
        "batch": "2022-26",
        "company": "SampleAuto Drives",
        "role": "Mechatronics Trainee",
        "expected_compensation": Decimal("4.80"),
        "confidence": "Medium-High",
        "compensation_source": "Sample Placement Report",
        "offer_type": "Intern + FTE",
        "post_date": date(2026, 2, 11),
        "needs_check": False,
    },
    # Batch 2021-25
    {
        "enrollment_no": "00899900008",
        "name": "Sample Student Neha Joshi",
        "branch": "AI-ML",
        "batch": "2021-25",
        "company": "SampleFin Tech",
        "role": "System Engineer",
        "expected_compensation": Decimal("4.20"),
        "confidence": "High",
        "compensation_source": "Sample Archive 2025",
        "offer_type": "Full-Time",
        "post_date": date(2025, 1, 18),
        "needs_check": False,
    },
    {
        "enrollment_no": "00899900008",
        "name": "Sample Student Neha Joshi",
        "branch": "AI-ML",
        "batch": "2021-25",
        "company": "SampleCloud Systems",
        "role": "Digital Specialist Engineer",
        "expected_compensation": Decimal("6.25"),
        "confidence": "High",
        "compensation_source": "Sample Archive 2025",
        "offer_type": "Full-Time",
        "post_date": date(2025, 4, 12),
        "needs_check": False,
    },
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
