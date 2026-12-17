"""Tests for Placement ORM constraints, leading-zero preservation, and configuration validation."""

from __future__ import annotations

from datetime import date, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, normalize_postgres_url
from app.models.placement import Placement
from app.services.normalization import (
    normalize_batch,
    normalize_branch,
    normalize_enrollment_no,
)


def test_normalize_not_found_and_nullable_fields():
    # Literal "Not found" (case/whitespace variants) and blanks map to NULL consistently
    for raw in ("Not found", "  not found  ", "NOT FOUND", "", "   ", None):
        assert normalize_enrollment_no(raw) is None
        assert normalize_branch(raw) is None
        assert normalize_batch(raw) is None

    # Valid values preserve content (including leading zeros in enrollment numbers)
    assert normalize_enrollment_no(" 00119051723 ") == "00119051723"
    assert normalize_branch("  AI-ML  ") == "AI-ML"
    assert normalize_batch(" 2023-27 ") == "2023-27"


def test_normalize_postgres_url():
    assert (
        normalize_postgres_url("postgres://u:p@host/db?sslmode=require")
        == "postgresql+psycopg://u:p@host/db?sslmode=require"
    )
    assert (
        normalize_postgres_url("postgresql://u:p@host/db")
        == "postgresql+psycopg://u:p@host/db"
    )


def test_settings_production_cors_validation():
    with pytest.raises(ValidationError):
        Settings(env="production", cors_origins="*")

    with pytest.raises(ValidationError):
        Settings(env="production", cors_origins="http://localhost:5173")

    valid = Settings(env="production", cors_origins="https://placement-tracker.netlify.app/")
    assert valid.allowed_origins == ["https://placement-tracker.netlify.app"]


def test_settings_roster_sizes_validation():
    settings = Settings(roster_sizes_json='{"2023-27": 240, "2022-26": 220}')
    assert settings.roster_sizes == {"2023-27": 240, "2022-26": 220}

    with pytest.raises(ValueError):
        _ = Settings(roster_sizes_json="not-json").roster_sizes

    with pytest.raises(ValueError):
        _ = Settings(roster_sizes_json='{"2023-27": 0}').roster_sizes

    with pytest.raises(ValueError):
        _ = Settings(roster_sizes_json='{"2023-27": true}').roster_sizes


def test_leading_zeros_and_timezone_aware_created_at(db_session):
    row = Placement(
        enrollment_no="00319011922",
        name="Leading Zero Student",
        branch="AI-ML",
        batch="2023-27",
        company="Acme Systems",
        role="Software Engineer",
        compensation_raw="6.5 LPA",
        comp_min_lpa=Decimal("6.50"),
        comp_max_lpa=Decimal("6.50"),
        comp_period="annual",
        post_date=date(2026, 12, 1),
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)

    assert row.enrollment_no == "00319011922"
    assert row.compensation_raw == "6.5 LPA"
    assert row.created_at.tzinfo is not None
    assert row.created_at.utcoffset() is not None
    assert row.created_at.astimezone(timezone.utc).tzinfo == timezone.utc


def test_database_check_constraints(db_session):
    with pytest.raises(IntegrityError):
        db_session.add(
            Placement(
                enrollment_no="00119051723",
                name="   ",
                company="Acme",
            )
        )
        db_session.commit()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.add(
            Placement(
                enrollment_no="00119051723",
                name="Valid Student",
                company="Acme",
                comp_min_lpa=Decimal("-1.00"),
                comp_max_lpa=Decimal("5.00"),
                comp_period="annual",
            )
        )
        db_session.commit()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.add(
            Placement(
                enrollment_no="00119051723",
                name="Valid Student",
                company="Acme",
                comp_min_lpa=Decimal("7.00"),
                comp_max_lpa=Decimal("5.00"),
                comp_period="annual",
            )
        )
        db_session.commit()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.add(
            Placement(
                enrollment_no="00119051723",
                name="Valid Student",
                company="Acme",
                comp_period="weekly",
            )
        )
        db_session.commit()
    db_session.rollback()

    with pytest.raises(IntegrityError):
        db_session.add(
            Placement(
                enrollment_no="   ",
                name="Valid Student",
                company="Acme",
            )
        )
        db_session.commit()
    db_session.rollback()
