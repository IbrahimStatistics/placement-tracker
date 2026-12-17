"""Tests for GET /api/stats calculations, exclusions, roster share, and scoping."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.models.placement import Placement


def test_stats_calculations_and_needs_check_exclusion(db_session, make_client):
    db_session.add_all(
        [
            # Student A: 2 offers at same company (tests distinct student count in by_company)
            Placement(
                enrollment_no="00119051723",
                name="Aarav",
                branch="AI-ML",
                batch="2023-27",
                company="Alpha Corp",
                role="Intern",
                expected_compensation=Decimal("4.00"),
                post_date=date(2026, 11, 1),
                needs_check=False,
            ),
            Placement(
                enrollment_no="00119051723",
                name="Aarav",
                branch="AI-ML",
                batch="2023-27",
                company="Alpha Corp",
                role="SDE-1",
                expected_compensation=Decimal("10.00"),
                post_date=date(2026, 12, 10),
                needs_check=False,
            ),
            # Student B: 2 offers at different companies
            Placement(
                enrollment_no="00219051723",
                name="Diya",
                branch="AI-DS",
                batch="2023-27",
                company="Alpha Corp",
                role="Analyst",
                expected_compensation=Decimal("6.00"),
                post_date=date(2026, 12, 1),
                needs_check=False,
            ),
            Placement(
                enrollment_no="00219051723",
                name="Diya",
                branch="AI-DS",
                batch="2023-27",
                company="Beta Labs",
                role="AI Engineer",
                expected_compensation=Decimal("8.00"),
                post_date=date(2026, 12, 15),
                needs_check=False,
            ),
            # Student C: needs_check=True -> counted in offers/students, EXCLUDED from package stats
            Placement(
                enrollment_no="00319051723",
                name="Kabir",
                branch="AI-ML",
                batch="2023-27",
                company="Gamma Inc",
                role="Engineer",
                expected_compensation=Decimal("40.00"),
                post_date=date(2026, 12, 16),
                needs_check=True,
            ),
            # Student D: missing compensation & missing enrollment
            Placement(
                enrollment_no=None,
                name="Unknown Enrollment",
                branch="IIoT",
                batch="2023-27",
                company="Beta Labs",
                role=None,
                expected_compensation=None,
                post_date=date(2026, 12, 17),
                needs_check=True,
            ),
        ]
    )
    db_session.commit()

    client = make_client(roster_sizes_json='{"2023-27": 60}')
    response = client.get("/api/stats?batch=2023-27")
    assert response.status_code == 200
    body = response.json()

    assert body["total_offers"] == 6
    assert body["total_placed_students"] == 3  # distinct non-null enrollment numbers
    assert body["total_companies"] == 3
    assert body["students_with_multiple_offers"] == 2
    assert body["roster_size"] == 60
    assert body["placement_share_available"] is True
    assert body["placement_share_percentage"] == 5.0

    # Verified compensations: [4.0, 6.0, 8.0, 10.0] -> avg=7.0, median=7.0, max=10.0
    assert body["verified_compensation_count"] == 4
    assert body["average_package"] == 7.0
    assert body["median_package"] == 7.0
    assert body["highest_package"] == 10.0

    assert body["by_company"] == [
        {
            "company": "Alpha Corp",
            "offers_count": 3,
            "students_count": 2,
            "roles_count": 3,
            "latest_post_date": "2026-12-10",
        },
        {
            "company": "Beta Labs",
            "offers_count": 2,
            "students_count": 1,
            "roles_count": 1,
            "latest_post_date": "2026-12-17",
        },
        {
            "company": "Gamma Inc",
            "offers_count": 1,
            "students_count": 1,
            "roles_count": 1,
            "latest_post_date": "2026-12-16",
        },
    ]
    assert body["recent_placements"][0]["name"] == "Unknown Enrollment"


def test_stats_roster_unavailable_behavior(db_session, make_client):
    db_session.add_all(
        [
            Placement(enrollment_no="001", name="One", branch="AI-ML", batch="2023-27", company="CoA"),
            Placement(enrollment_no="002", name="Two", branch="AI-ML", batch="2021-25", company="CoA"),
        ]
    )
    db_session.commit()

    # Only 2023-27 configured, 2021-25 missing -> unfiltered placement share unavailable
    client = make_client(roster_sizes_json='{"2023-27": 100}')

    unfiltered = client.get("/api/stats").json()
    assert unfiltered["roster_size"] is None
    assert unfiltered["placement_share_percentage"] is None
    assert unfiltered["placement_share_available"] is False

    # Branch filter -> batch roster unavailable for single branch
    by_branch = client.get("/api/stats?batch=2023-27&branch=AI-ML").json()
    assert by_branch["roster_size"] is None
    assert by_branch["placement_share_percentage"] is None
    assert by_branch["placement_share_available"] is False

    # Unconfigured batch -> unavailable
    missing_batch = client.get("/api/stats?batch=2021-25").json()
    assert missing_batch["roster_size"] is None
    assert missing_batch["placement_share_available"] is False

    # Configured batch -> available
    configured = client.get("/api/stats?batch=2023-27").json()
    assert configured["roster_size"] == 100
    assert configured["placement_share_percentage"] == 1.0
    assert configured["placement_share_available"] is True

    # All active batches configured -> summed roster size and valid percentage
    all_configured_client = make_client(roster_sizes_json='{"2023-27": 100, "2021-25": 100}')
    all_stats = all_configured_client.get("/api/stats").json()
    assert all_stats["roster_size"] == 200
    assert all_stats["placement_share_percentage"] == 1.0
    assert all_stats["placement_share_available"] is True


def test_stats_empty_database(make_client):
    client = make_client(roster_sizes_json="{}")
    res = client.get("/api/stats")
    assert res.status_code == 200
    body = res.json()
    assert body["total_offers"] == 0
    assert body["total_placed_students"] == 0
    assert body["average_package"] is None
    assert body["median_package"] is None
    assert body["highest_package"] is None
    assert body["roster_size"] is None
    assert body["placement_share_available"] is False
