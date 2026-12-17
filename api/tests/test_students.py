"""Tests for GET /api/students and GET /api/student."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.models.placement import Placement
from app.services.student_identity import build_student_key, normalize_student_name, student_key_sql


def _seed_grouping_fixture(db_session):
    db_session.add_all(
        [
            # Enrolled multi-offer student with different post_dates and offer_types
            Placement(
                enrollment_no="00119051723",
                name="Nistha Jha",
                branch="A&R",
                batch="2023-27",
                company="Codeyoung",
                role="Sales Specialist",
                compensation_raw="8.45 LPA",
                comp_min_lpa=Decimal("8.45"),
                comp_max_lpa=Decimal("8.45"),
                comp_period="annual",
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
                compensation_raw="Not found",
                comp_min_lpa=None,
                comp_max_lpa=None,
                comp_period="unknown",
                offer_type="Internship",
                post_date=date(2026, 12, 17),
            ),
            # Enrolled multi-offer student with IDENTICAL post_date -> highest id wins deterministically
            Placement(
                enrollment_no="00219052023",
                name="Vikas Mallick",
                branch="A&R",
                batch="2023-27",
                company="MindSeekers",
                role="BDA",
                compensation_raw="8 LPA",
                comp_min_lpa=Decimal("8.00"),
                comp_max_lpa=Decimal("8.00"),
                comp_period="annual",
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
                compensation_raw="2.5 - 4.5 LPA",
                comp_min_lpa=Decimal("2.50"),
                comp_max_lpa=Decimal("4.50"),
                comp_period="annual",
                offer_type="Intern + FTE",
                post_date=date(2026, 12, 17),
            ),
            # Single-offer enrolled student (tests wildcard search escaping too)
            Placement(
                enrollment_no="00319051623",
                name="Rohan_100% Test",
                branch="AI-ML",
                batch="2022-26",
                company="Infosys",
                role="System Engineer",
                compensation_raw="3.6 LPA",
                comp_min_lpa=Decimal("3.60"),
                comp_max_lpa=Decimal("3.60"),
                comp_period="annual",
                offer_type="Full-Time",
                post_date=date(2026, 5, 10),
            ),
            # NULL enrollment student with 2 offers and case/whitespace variations -> MUST group as 1 student
            Placement(
                enrollment_no=None,
                name="John Doe",
                branch="IIoT",
                batch="2023-27",
                company="Company A",
                role="Software Engineer",
                compensation_raw="5 LPA",
                comp_min_lpa=Decimal("5.00"),
                comp_max_lpa=Decimal("5.00"),
                comp_period="annual",
                offer_type="Full-Time",
                post_date=date(2026, 12, 10),
                needs_check=True,
            ),
            Placement(
                enrollment_no=None,
                name="  JOHN DOE  ",
                branch="IIoT",
                batch="2023-27",
                company="Company B",
                role="Data Analyst",
                compensation_raw="25K / month",
                comp_min_lpa=Decimal("3.00"),
                comp_max_lpa=Decimal("3.00"),
                comp_period="monthly",
                offer_type="Internship",
                post_date=date(2026, 12, 16),
                needs_check=True,
            ),
            # Separate NULL enrollment student with 1 offer
            Placement(
                enrollment_no=None,
                name="Jane Doe",
                branch="AI-ML",
                batch="2023-27",
                company="Info Edge",
                role="SDET",
                compensation_raw="10 LPA",
                comp_min_lpa=Decimal("10.00"),
                comp_max_lpa=Decimal("10.00"),
                comp_period="annual",
                offer_type="Full-Time",
                post_date=date(2026, 12, 15),
                needs_check=True,
            ),
        ]
    )
    db_session.commit()


def test_students_grouping_composite_identity_and_representative_offer(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    res = client.get("/api/students?limit=25&offset=0")
    assert res.status_code == 200
    data = res.json()

    # 3 enrolled students + 2 NULL-enrollment students (John Doe grouped x2, Jane Doe x1) = 5
    assert data["total"] == 5
    by_key = {row["student_key"]: row for row in data["items"]}

    assert by_key["enr:00119051723"]["company"] == "Winsol Hybrid Power"
    assert by_key["enr:00119051723"]["total_offers"] == 2

    # Same post_date (2026-12-17): later inserted row (CoPilot Networks) wins deterministically
    assert by_key["enr:00219052023"]["company"] == "CoPilot Networks"
    assert by_key["enr:00219052023"]["total_offers"] == 2

    # NULL enrollment fallback grouping (John Doe + JOHN DOE grouped together, latest offer displayed)
    assert by_key["name:john doe"]["enrollment_no"] is None
    assert by_key["name:john doe"]["company"] == "Company B"
    assert by_key["name:john doe"]["total_offers"] == 2
    assert by_key["name:john doe"]["comp_min_lpa"] == 3.0
    assert by_key["name:john doe"]["comp_period"] == "monthly"

    assert by_key["name:jane doe"]["total_offers"] == 1


def test_students_filter_preserves_total_offers_and_multi_only(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    # Enrolled student filtered by company keeps total_offers=2
    res = client.get("/api/students?company=Codeyoung")
    assert res.status_code == 200
    data = res.json()
    assert data["total"] == 1
    assert data["items"][0]["student_key"] == "enr:00119051723"
    assert data["items"][0]["company"] == "Codeyoung"
    assert data["items"][0]["total_offers"] == 2

    # Fallback NULL-enrollment student filtered by company keeps total_offers=2
    fallback_filtered = client.get("/api/students?company=Company+A").json()
    assert fallback_filtered["total"] == 1
    assert fallback_filtered["items"][0]["student_key"] == "name:john doe"
    assert fallback_filtered["items"][0]["total_offers"] == 2

    # multi_only includes both enrolled multi-offer and NULL-enrollment multi-offer students
    multi = client.get("/api/students?multi_only=true").json()
    assert multi["total"] == 3
    assert {r["student_key"] for r in multi["items"]} == {
        "enr:00119051723",
        "enr:00219052023",
        "name:john doe",
    }


def test_students_search_filters_sorting_and_pagination(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    # Wildcard '%' in q matches literal '%'
    search_pct = client.get("/api/students?q=100%25").json()
    assert search_pct["total"] == 1
    assert search_pct["items"][0]["student_key"] == "enr:00319051623"

    by_branch = client.get("/api/students?branch=AI-ML&batch=2022-26").json()
    assert by_branch["total"] == 1
    assert by_branch["items"][0]["student_key"] == "enr:00319051623"

    by_offer_type = client.get("/api/students?offer_type=Intern+%2B+FTE").json()
    assert by_offer_type["total"] == 1
    assert by_offer_type["items"][0]["student_key"] == "enr:00219052023"
    assert by_offer_type["items"][0]["total_offers"] == 2

    by_role = client.get("/api/students?q=sdet").json()
    assert by_role["total"] == 1
    assert by_role["items"][0]["student_key"] == "name:jane doe"

    # Reject non-whitelisted sort fields
    invalid_sort = client.get("/api/students?sort=malicious_sql")
    assert invalid_sort.status_code == 422

    # Deterministic pagination across pages
    page1 = client.get("/api/students?sort=post_date&dir=desc&limit=2&offset=0").json()
    page2 = client.get("/api/students?sort=post_date&dir=desc&limit=2&offset=2").json()
    page3 = client.get("/api/students?sort=post_date&dir=desc&limit=2&offset=4").json()

    seen_keys = [r["student_key"] for r in page1["items"] + page2["items"] + page3["items"]]
    assert len(seen_keys) == 5
    assert len(set(seen_keys)) == 5

    # Sort by package midpoint descending (nulls last)
    pkg_desc = client.get("/api/students?sort=package&dir=desc").json()
    assert [r["student_key"] for r in pkg_desc["items"]] == [
        "name:jane doe",       # 10.0 LPA
        "enr:00319051623",     # 3.6 LPA
        "enr:00219052023",     # (2.5 + 4.5) / 2 = 3.5 LPA
        "name:john doe",       # 3.0 LPA (monthly annualized)
        "enr:00119051723",     # None (nulls last)
    ]


def test_student_detail_endpoint(db_session, make_client):
    _seed_grouping_fixture(db_session)
    client = make_client()

    # 1. Enrolled student with multiple offers via URL-encoded composite key
    enrolled_res = client.get("/api/student?key=enr%3A00119051723")
    assert enrolled_res.status_code == 200
    enrolled = enrolled_res.json()
    assert enrolled["student_key"] == "enr:00119051723"
    assert enrolled["enrollment_no"] == "00119051723"
    assert enrolled["name"] == "Nistha Jha"
    assert enrolled["total_offers"] == 2
    assert [o["company"] for o in enrolled["offers"]] == [
        "Winsol Hybrid Power",
        "Codeyoung",
    ]
    assert enrolled["offers"][1]["compensation_raw"] == "8.45 LPA"
    assert enrolled["offers"][1]["comp_min_lpa"] == 8.45

    # 2. Student without enrollment number & multiple offers (URL-encoded space)
    fallback_res = client.get("/api/student?key=name%3Ajohn%20doe")
    assert fallback_res.status_code == 200
    fallback = fallback_res.json()
    assert fallback["student_key"] == "name:john doe"
    assert fallback["enrollment_no"] is None
    assert fallback["total_offers"] == 2
    assert [o["company"] for o in fallback["offers"]] == ["Company B", "Company A"]
    assert fallback["offers"][0]["comp_period"] == "monthly"
    assert fallback["offers"][0]["comp_min_lpa"] == 3.0

    # 3. Case-insensitive and whitespace-normalized fallback matching
    noisy_res = client.get("/api/student?key=name%3A%20%20JOHN%20DOE%20%20")
    assert noisy_res.status_code == 200
    assert noisy_res.json()["student_key"] == "name:john doe"
    assert noisy_res.json()["total_offers"] == 2

    # 4. Student with single offer
    single_res = client.get("/api/student?key=name%3Ajane%20doe")
    assert single_res.status_code == 200
    assert single_res.json()["total_offers"] == 1
    assert single_res.json()["offers"][0]["company"] == "Info Edge"

    # 5. Nonexistent students and invalid/empty keys return 404; missing key returns 422
    assert client.get("/api/student?key=enr%3A99999999999").status_code == 404
    assert client.get("/api/student?key=name%3Anobody%20here").status_code == 404
    assert client.get("/api/student?key=invalid_key").status_code == 404
    assert client.get("/api/student?key=enr%3A").status_code == 404
    assert client.get("/api/student?key=name%3A%20%20").status_code == 404
    assert client.get("/api/student?key=").status_code == 404
    assert client.get("/api/student").status_code == 422

    # 6. Legacy path-parameter route is no longer mounted
    assert client.get("/api/students/enr:00119051723").status_code == 404


def test_ascii_whitespace_identity_python_sql_equivalence(db_session):
    """Verify Python and PostgreSQL btrim produce identical fallback student keys."""
    cases = [
        ("John Doe", "john doe"),
        (" John Doe ", "john doe"),
        ("John Doe\t", "john doe"),
        ("\nJohn Doe\n", "john doe"),
        ("\t John Doe \n", "john doe"),
        ("\r\f\vJohn Doe\v\f\r", "john doe"),
    ]
    for raw_name, expected_norm in cases:
        assert normalize_student_name(raw_name) == expected_norm
        expected_key = f"name:{expected_norm}"
        assert build_student_key(None, raw_name) == expected_key

        row = Placement(enrollment_no=None, name=raw_name, company="Acme Co")
        db_session.add(row)
        db_session.flush()

        sql_key = db_session.scalar(select(student_key_sql()).where(Placement.id == row.id))
        assert sql_key == expected_key
        db_session.rollback()


def test_ascii_whitespace_grouping_across_endpoints(db_session, make_client):
    """Two NULL-enrollment offers differing only by ASCII whitespace group cleanly everywhere."""
    db_session.add_all(
        [
            Placement(
                enrollment_no=None,
                name="John Doe\t",
                branch="AI-ML",
                batch="2023-27",
                company="Alpha Corp",
                role="Developer",
                post_date=date(2026, 12, 1),
            ),
            Placement(
                enrollment_no=None,
                name="\t JOHN DOE \n",
                branch="AI-ML",
                batch="2023-27",
                company="Beta Corp",
                role="Analyst",
                post_date=date(2026, 12, 10),
            ),
        ]
    )
    db_session.commit()

    client = make_client(roster_sizes_json='{"2023-27": 10}')

    students_res = client.get("/api/students")
    assert students_res.status_code == 200
    students_data = students_res.json()
    assert students_data["total"] == 1
    assert students_data["items"][0]["student_key"] == "name:john doe"
    assert students_data["items"][0]["name"] == "JOHN DOE"
    assert students_data["items"][0]["total_offers"] == 2
    assert students_data["items"][0]["company"] == "Beta Corp"

    multi_res = client.get("/api/students?multi_only=true")
    assert multi_res.status_code == 200
    assert multi_res.json()["total"] == 1

    stats_res = client.get("/api/stats?batch=2023-27")
    assert stats_res.status_code == 200
    assert stats_res.json()["total_offers"] == 2
    assert stats_res.json()["total_placed_students"] == 1
    assert stats_res.json()["students_with_multiple_offers"] == 1

    detail_res = client.get("/api/student?key=name%3A%09John%20Doe%0A")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["student_key"] == "name:john doe"
    assert detail["total_offers"] == 2
    assert [o["company"] for o in detail["offers"]] == ["Beta Corp", "Alpha Corp"]
