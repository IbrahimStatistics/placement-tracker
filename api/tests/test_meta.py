"""Tests for GET /health and GET /api/meta."""

from __future__ import annotations

from app.models.placement import Placement
from app.services.normalization import (
    normalize_batch,
    normalize_branch,
    normalize_enrollment_no,
)


def test_health_endpoint(make_client):
    client = make_client()
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_meta_empty_database(make_client):
    client = make_client()
    response = client.get("/api/meta")
    assert response.status_code == 200
    assert response.json() == {
        "batches": [],
        "branches": [],
        "companies": [],
        "offer_types": [],
    }


def test_meta_deduplicated_and_sorted(db_session, make_client):
    db_session.add_all(
        [
            Placement(
                enrollment_no="001",
                name="Student One",
                branch="IIoT",
                batch="2021-25",
                company="zeta Corp",
                offer_type="Internship",
            ),
            Placement(
                enrollment_no="002",
                name="Student Two",
                branch="AI-ML",
                batch="2023-27",
                company="Alpha Tech",
                offer_type="Full-Time",
            ),
            Placement(
                enrollment_no="003",
                name="Student Three",
                branch="AI-ML",
                batch="2022-26",
                company="Alpha Tech",
                offer_type=None,
            ),
            Placement(
                enrollment_no=None,
                name="Student Four",
                branch=None,
                batch=None,
                company="Beta Works",
                offer_type="Intern + FTE",
            ),
            Placement(
                enrollment_no=normalize_enrollment_no("Not found"),
                name="Student Five",
                branch=normalize_branch("Not found"),
                batch=normalize_batch("Not found"),
                company="Alpha Tech",
                offer_type="Not found",
            ),
        ]
    )
    db_session.commit()

    client = make_client()
    response = client.get("/api/meta")
    assert response.status_code == 200
    assert response.json() == {
        "batches": ["2023-27", "2022-26", "2021-25"],
        "branches": ["AI-ML", "IIoT"],
        "companies": ["Alpha Tech", "Beta Works", "zeta Corp"],
        "offer_types": ["Full-Time", "Intern + FTE", "Internship"],
    }
