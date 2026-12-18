"""Tests for GET /api/batches per-batch metrics, roster share reuse, and query count."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import event

from app.models.placement import Placement


def _seed_batches_fixture(db_session):
    db_session.add_all(
        [
            # Batch 2023-27: 3 offers across 2 distinct students (one enrolled w/ 2 offers, one NULL-enrollment)
            Placement(
                enrollment_no="00119051723",
                name="Aarav Sharma",
                branch="AI-DS",
                batch="2023-27",
                company="Alpha Corp",
                role="SDE",
                compensation_raw="8 LPA",
                comp_min_lpa=Decimal("8.00"),
                comp_max_lpa=Decimal("8.00"),
                comp_period="annual",
                post_date=date(2026, 12, 1),
            ),
            Placement(
                enrollment_no="00119051723",
                name="Aarav Sharma",
                branch="AI-DS",
                batch="2023-27",
                company="Beta Labs",
                role="Analyst",
                compensation_raw="9 LPA",
                comp_min_lpa=Decimal("9.00"),
                comp_max_lpa=Decimal("9.00"),
                comp_period="annual",
                post_date=date(2026, 12, 10),
            ),
            Placement(
                enrollment_no=None,
                name="  diya mehta\t",
                branch="AI-ML",
                batch="2023-27",
                company="Gamma Inc",
                role="ML Intern",
                compensation_raw="25K / month",
                comp_min_lpa=Decimal("3.00"),
                comp_max_lpa=Decimal("3.00"),
                comp_period="monthly",
                post_date=date(2026, 12, 5),
            ),
            # Batch 2022-26: 2 offers belonging to ONE NULL-enrollment student (case/whitespace equivalent)
            Placement(
                enrollment_no=None,
                name="Rohan Verma",
                branch="IIoT",
                batch="2022-26",
                company="Delta Works",
                role="Embedded",
                post_date=date(2026, 6, 15),
            ),
            Placement(
                enrollment_no=None,
                name="  ROHAN VERMA\n",
                branch="IIoT",
                batch="2022-26",
                company="Epsilon IoT",
                role="IoT Engineer",
                post_date=date(2026, 7, 1),
            ),
            # Batch NULL: 2 offers across 2 distinct students -> must appear once and last
            Placement(
                enrollment_no="00919051723",
                name="Neha Iyer",
                branch="AI-DS",
                batch=None,
                company="Zeta Systems",
                role="QA",
            ),
            Placement(
                enrollment_no=None,
                name="Kabir Patel",
                branch="A&R",
                batch=None,
                company="Zeta Systems",
                role="Robotics",
            ),
        ]
    )
    db_session.commit()


def test_batches_counts_identity_ordering_and_roster_share_consistency(
    db_session, make_client
):
    _seed_batches_fixture(db_session)
    # 2023-27 has roster 200; 2022-26 intentionally unconfigured; NULL batch must never invent denominator.
    client = make_client(roster_sizes_json='{"2023-27": 200}')

    res = client.get("/api/batches")
    assert res.status_code == 200
    items = res.json()["items"]

    assert [row["batch"] for row in items] == ["2023-27", "2022-26", None]

    batch_2023 = items[0]
    assert batch_2023 == {
        "batch": "2023-27",
        "offers_count": 3,
        "students_count": 2,
        "roster_size": 200,
        "placement_share_percentage": 1.0,
        "placement_share_available": True,
    }

    # Matches /api/stats?batch=2023-27 identically
    stats_2023 = client.get("/api/stats?batch=2023-27").json()
    assert stats_2023["roster_size"] == batch_2023["roster_size"]
    assert stats_2023["placement_share_percentage"] == batch_2023["placement_share_percentage"]
    assert stats_2023["placement_share_available"] == batch_2023["placement_share_available"]

    batch_2022 = items[1]
    assert batch_2022 == {
        "batch": "2022-26",
        "offers_count": 2,
        "students_count": 1,
        "roster_size": None,
        "placement_share_percentage": None,
        "placement_share_available": False,
    }

    batch_null = items[2]
    assert batch_null == {
        "batch": None,
        "offers_count": 2,
        "students_count": 2,
        "roster_size": None,
        "placement_share_percentage": None,
        "placement_share_available": False,
    }


def test_batches_branch_filter_and_missing_roster_config(db_session, make_client):
    _seed_batches_fixture(db_session)
    client = make_client(roster_sizes_json='{"2023-27": 200, "2022-26": 180}')

    # Branch filter scopes offers/students and marks placement share unavailable cleanly
    res = client.get("/api/batches?branch=AI-DS")
    assert res.status_code == 200
    items = res.json()["items"]
    assert [row["batch"] for row in items] == ["2023-27", None]
    assert items[0] == {
        "batch": "2023-27",
        "offers_count": 2,
        "students_count": 1,
        "roster_size": None,
        "placement_share_percentage": None,
        "placement_share_available": False,
    }
    assert items[1]["offers_count"] == 1
    assert items[1]["students_count"] == 1
    assert items[1]["placement_share_available"] is False

    # Missing roster configuration completely
    empty_roster_client = make_client(roster_sizes_json="{}")
    res_no_roster = empty_roster_client.get("/api/batches")
    assert res_no_roster.status_code == 200
    for row in res_no_roster.json()["items"]:
        assert row["roster_size"] is None
        assert row["placement_share_percentage"] is None
        assert row["placement_share_available"] is False


def test_batches_executes_single_query_without_n_plus_one(db_session, make_client):
    # Create 10 distinct batches to verify SQL query count remains constant (1 query)
    for idx in range(10):
        year = 2015 + idx
        db_session.add(
            Placement(
                enrollment_no=f"0011905{idx:04d}",
                name=f"Student {idx}",
                branch="AI-DS",
                batch=f"{year}-{(year + 4) % 100:02d}",
                company=f"Company {idx}",
                role="Engineer",
            )
        )
    db_session.commit()

    client = make_client(roster_sizes_json="{}")
    engine = db_session.get_bind()
    executed: list[str] = []

    def _capture(_conn, _cursor, statement, _params, _ctx, _many):
        executed.append(statement)

    event.listen(engine, "before_cursor_execute", _capture)
    try:
        res = client.get("/api/batches")
    finally:
        event.remove(engine, "before_cursor_execute", _capture)

    assert res.status_code == 200
    assert len(res.json()["items"]) == 10
    assert len(executed) == 1
