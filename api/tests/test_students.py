"""Tests for GET /api/students grouping, representative selection, filtering, sorting, pagination."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.models.placement import Placement


def _seed_grouping_fixture(db_session):
    db_session.add_all(
        [
            # Multi-offer student with different post_dates and offer_types
            Placement(
                enrollment_no="00119051723",
                name="Nistha Jha",
                branch="A&R",
                batch="2023-27",
                company="Codeyoung",
                role="Sales Specialist",
                expected_compensation=Decimal("8.45"),
                offer_type="Full-Time",
                post_date=date(2026, 11, 28),
            ),
            Placement(
                enrollment_no="00119051723",
                name="Nistha Jha",
                branch="A&R",
                batch="2023-27",
                company="Winsol Hybrid Power",
                role="Design Intern",
                expected_compensation=None,
                offer_type="Internship",
                post_date=date(2026, 12, 17),
            ),
            # Multi-offer student with IDENTICAL post_date -> highest id wins deterministically
            Placement(
                enrollment_no="00219052023",
                name="Vikas Mallick",
                branch="A&R",
                batch="2023-27",
                company="MindSeekers",
                role="BDA",
                expected_compensation=Decimal("8.00"),
                offer_type="Full-Time",
                post_date=date(2026, 12, 17),
            ),
            Placement(
                enrollment_no="00219052023",
                name="Vikas Mallick",
                branch="A&R",
                batch="2023-27",
                company="CoPilot Networks",
                role="Trainee Engineer",
                expected_compensation=Decimal("3.50"),
                offer_type="Intern + FTE",
                post_date=date(2026, 12, 17),
            ),
            # Single-offer student
            Placement(
                enrollment_no="00319051623",
                name="Rohan_100% Test",
                branch="AI-ML",
                batch="2022-26",
                company="Infosys",
                role="System Engineer",
                expected_compensation=Decimal("3.60"),
                offer_type="Full-Time",
                post_date=date(2026, 5, 10),
            ),
            # Two separate rows with enrollment_no=None must NOT merge
            Placement(
                enrollment_no=None,
                name="Lavya Missing",
                branch="IIoT",
                batch="2023-27",
                company="Winsol Hybrid Power",
                role="Design Intern",
                offer_type="Internship",
                post_date=date(2026, 12, 17),
                needs_check=True,
            ),
            Placement(
                enrollment_no=None,
                name="Archit Missing",
                branch="AI-ML",
                batch="2023-27",
                company="Info Edge",
                role="SDET",
                expected_compensation=Decimal("10.00"),
                offer_type="Full-Time",
                post_date=date(2026, 12, 16),
                needs_check=True,
            ),
        ]
    )
    db_session.commit()


def test_students_grouping_and_representative_offer(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    res = client.get("/api/students?limit=25&offset=0")
    assert res.status_code == 200
    data = res.json()

    # 3 distinct enrollment numbers + 2 unmerged missing-enrollment rows = 5 student rows
    assert data["total"] == 5
    by_enr = {row["enrollment_no"]: row for row in data["items"] if row["enrollment_no"]}

    assert by_enr["00119051723"]["company"] == "Winsol Hybrid Power"
    assert by_enr["00119051723"]["total_offers"] == 2

    # Same post_date (2026-12-17): later inserted row (CoPilot Networks) wins deterministically
    assert by_enr["00219052023"]["company"] == "CoPilot Networks"
    assert by_enr["00219052023"]["total_offers"] == 2


def test_students_company_and_offer_type_filter_preserves_total_offers(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    res = client.get("/api/students?company=Codeyoung")
    assert res.status_code == 200
    data = res.json()

    assert data["total"] == 1
    row = data["items"][0]
    assert row["enrollment_no"] == "00119051723"
    assert row["company"] == "Codeyoung"
    # Total offers reflects ALL offers for this student, not only the filtered company
    assert row["total_offers"] == 2


def test_students_multi_only_and_search_escaping(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    multi = client.get("/api/students?multi_only=true").json()
    assert multi["total"] == 2
    assert {r["enrollment_no"] for r in multi["items"]} == {"00119051723", "00219052023"}

    # Wildcard '%' in q should match literal '%' in 'Rohan_100% Test', not match everyone
    search_pct = client.get("/api/students?q=100%25").json()
    assert search_pct["total"] == 1
    assert search_pct["items"][0]["enrollment_no"] == "00319051623"

    # Filter by branch, batch, offer_type, and q by role/enrollment
    by_branch = client.get("/api/students?branch=AI-ML&batch=2022-26").json()
    assert by_branch["total"] == 1
    assert by_branch["items"][0]["enrollment_no"] == "00319051623"

    by_offer_type = client.get("/api/students?offer_type=Intern+%2B+FTE").json()
    assert by_offer_type["total"] == 1
    assert by_offer_type["items"][0]["enrollment_no"] == "00219052023"
    assert by_offer_type["items"][0]["total_offers"] == 2

    by_role = client.get("/api/students?q=sdet").json()
    assert by_role["total"] == 1
    assert by_role["items"][0]["name"] == "Archit Missing"


def test_students_sorting_whitelist_and_deterministic_pagination(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    invalid_sort = client.get("/api/students?sort=malicious_sql")
    assert invalid_sort.status_code == 422

    page1 = client.get("/api/students?sort=post_date&dir=desc&limit=2&offset=0").json()
    page2 = client.get("/api/students?sort=post_date&dir=desc&limit=2&offset=2").json()
    page3 = client.get("/api/students?sort=post_date&dir=desc&limit=2&offset=4").json()

    seen_ids = [r["placement_id"] for r in page1["items"] + page2["items"] + page3["items"]]
    assert len(seen_ids) == 5
    assert len(set(seen_ids)) == 5

    comp_desc = client.get("/api/students?sort=expected_compensation&dir=desc").json()
    # Non-null compensations come first in descending order; nulls come last
    comps = [r["expected_compensation"] for r in comp_desc["items"]]
    assert comps == [10.0, 3.6, 3.5, None, None]
