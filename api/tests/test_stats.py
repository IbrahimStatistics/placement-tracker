"""Tests for GET /api/stats calculations, identity counting, compensation rules, and roster share."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.models.placement import Placement


def test_stats_annual_midpoint_max_and_exclusions(db_session, make_client):
    db_session.add_all(
        [
            # Student A: 2 offers at Alpha Corp (1 monthly excluded from annual stats, 1 annual included)
            Placement(
                enrollment_no="00119051723",
                name="Aarav",
                branch="AI-ML",
                batch="2023-27",
                company="Alpha Corp",
                role="Intern",
                compensation_raw="25K / month",
                comp_min_lpa=Decimal("3.00"),
                comp_max_lpa=Decimal("3.00"),
                comp_period="monthly",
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
                compensation_raw="10 LPA",
                comp_min_lpa=Decimal("10.00"),
                comp_max_lpa=Decimal("10.00"),
                comp_period="annual",
                post_date=date(2026, 12, 10),
                needs_check=False,
            ),
            # Student B: annual range 4.25 - 5.75 LPA (midpoint=5.00, max=5.75) and 6 LPA
            Placement(
                enrollment_no="00219051723",
                name="Diya",
                branch="AI-DS",
                batch="2023-27",
                company="Alpha Corp",
                role="Analyst",
                compensation_raw="6 LPA",
                comp_min_lpa=Decimal("6.00"),
                comp_max_lpa=Decimal("6.00"),
                comp_period="annual",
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
                compensation_raw="4.25 - 5.75 LPA",
                comp_min_lpa=Decimal("4.25"),
                comp_max_lpa=Decimal("5.75"),
                comp_period="annual",
                post_date=date(2026, 12, 15),
                needs_check=False,
            ),
            # Student C: verified annual 12 - 16 LPA (midpoint=14.00, max=16.00 -> sets highest_package=16.0)
            Placement(
                enrollment_no="00419051723",
                name="Meera",
                branch="AI-DS",
                batch="2023-27",
                company="Delta Systems",
                role="Platform Engineer",
                compensation_raw="12 - 16 LPA",
                comp_min_lpa=Decimal("12.00"),
                comp_max_lpa=Decimal("16.00"),
                comp_period="annual",
                post_date=date(2026, 12, 12),
                needs_check=False,
            ),
            # Student D: needs_check=True -> excluded from package stats
            Placement(
                enrollment_no="00319051723",
                name="Kabir",
                branch="AI-ML",
                batch="2023-27",
                company="Gamma Inc",
                role="Engineer",
                compensation_raw="40 LPA",
                comp_min_lpa=Decimal("40.00"),
                comp_max_lpa=Decimal("40.00"),
                comp_period="annual",
                post_date=date(2026, 12, 16),
                needs_check=True,
            ),
            # Student E: NULL enrollment, unknown compensation
            Placement(
                enrollment_no=None,
                name="Unknown Enrollment",
                branch="IIoT",
                batch="2023-27",
                company="Beta Labs",
                role=None,
                compensation_raw="Not found",
                comp_min_lpa=None,
                comp_max_lpa=None,
                comp_period="unknown",
                post_date=date(2026, 12, 17),
                needs_check=True,
            ),
        ]
    )
    db_session.commit()

    client = make_client(roster_sizes_json='{"2023-27": 50}')
    response = client.get("/api/stats?batch=2023-27")
    assert response.status_code == 200
    body = response.json()

    assert body["total_offers"] == 7
    assert body["total_placed_students"] == 5  # 4 enrolled + 1 fallback name:unknown enrollment
    assert body["total_companies"] == 4
    assert body["students_with_multiple_offers"] == 2
    assert body["roster_size"] == 50
    assert body["placement_share_available"] is True
    assert body["placement_share_percentage"] == 10.0

    # Verified annual midpoints: [5.00, 6.00, 10.00, 14.00]
    # avg = 35 / 4 = 8.75, median = (6 + 10) / 2 = 8.0, highest = MAX(comp_max_lpa) = 16.0
    assert body["verified_compensation_count"] == 4
    assert body["average_package"] == 8.75
    assert body["median_package"] == 8.0
    assert body["highest_package"] == 16.0

    by_comp = {c["company"]: c for c in body["by_company"]}
    assert by_comp["Alpha Corp"]["offers_count"] == 3
    assert by_comp["Alpha Corp"]["students_count"] == 2
    assert by_comp["Beta Labs"]["offers_count"] == 2
    assert by_comp["Beta Labs"]["students_count"] == 2  # Diya + Unknown Enrollment
    assert body["recent_placements"][0]["student_key"] == "name:unknown enrollment"


def test_stats_composite_identity_regression(db_session, make_client):
    """Verify exact regression counts:
    - Student A (enrollment + 2 offers)
    - Student B (NULL enrollment + 2 offers, case/whitespace variation)
    - Student C (NULL enrollment + 1 offer)
    => total_offers=5, total_placed_students=3, students_with_multiple_offers=2
    """
    db_session.add_all(
        [
            Placement(
                enrollment_no="12345",
                name="Student A",
                branch="AI-ML",
                batch="2023-27",
                company="Company X",
                post_date=date(2026, 12, 1),
            ),
            Placement(
                enrollment_no="12345",
                name="Student A",
                branch="AI-ML",
                batch="2023-27",
                company="Company Y",
                post_date=date(2026, 12, 2),
            ),
            Placement(
                enrollment_no=None,
                name="John Doe",
                branch="AI-DS",
                batch="2023-27",
                company="Company X",
                post_date=date(2026, 12, 3),
            ),
            Placement(
                enrollment_no=None,
                name="  JOHN DOE  ",
                branch="AI-DS",
                batch="2023-27",
                company="Company X",
                post_date=date(2026, 12, 4),
            ),
            Placement(
                enrollment_no=None,
                name="Jane Doe",
                branch="IIoT",
                batch="2023-27",
                company="Company Z",
                post_date=date(2026, 12, 5),
            ),
        ]
    )
    db_session.commit()

    client = make_client(roster_sizes_json='{"2023-27": 100}')
    body = client.get("/api/stats?batch=2023-27").json()

    assert body["total_offers"] == 5
    assert body["total_placed_students"] == 3
    assert body["students_with_multiple_offers"] == 2

    by_comp = {c["company"]: c for c in body["by_company"]}
    # Company X has 1 offer from Student A + 2 offers from Student B -> 3 offers, 2 distinct students
    assert by_comp["Company X"]["offers_count"] == 3
    assert by_comp["Company X"]["students_count"] == 2


def test_stats_roster_unavailable_behavior(db_session, make_client):
    db_session.add_all(
        [
            Placement(enrollment_no="001", name="One", branch="AI-ML", batch="2023-27", company="CoA"),
            Placement(enrollment_no="002", name="Two", branch="AI-ML", batch="2021-25", company="CoA"),
        ]
    )
    db_session.commit()

    client = make_client(roster_sizes_json='{"2023-27": 100}')

    unfiltered = client.get("/api/stats").json()
    assert unfiltered["roster_size"] is None
    assert unfiltered["placement_share_percentage"] is None
    assert unfiltered["placement_share_available"] is False

    by_branch = client.get("/api/stats?batch=2023-27&branch=AI-ML").json()
    assert by_branch["roster_size"] is None
    assert by_branch["placement_share_percentage"] is None
    assert by_branch["placement_share_available"] is False

    missing_batch = client.get("/api/stats?batch=2021-25").json()
    assert missing_batch["roster_size"] is None
    assert missing_batch["placement_share_available"] is False

    configured = client.get("/api/stats?batch=2023-27").json()
    assert configured["roster_size"] == 100
    assert configured["placement_share_percentage"] == 1.0
    assert configured["placement_share_available"] is True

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
