"""Tests for GET /api/companies aggregation, filtering, escaping, sorting, pagination, and query count."""

from __future__ import annotations

from datetime import date

from sqlalchemy import event

from app.models.placement import Placement


def _seed_companies_fixture(db_session):
    db_session.add_all(
        [
            # Alpha Tech: 3 offers across 2 distinct students (one enrolled 2x, one NULL-enrollment), 2 non-NULL roles
            Placement(
                enrollment_no="00119051723",
                name="Aarav",
                branch="AI-DS",
                batch="2022-26",
                company="Alpha Tech",
                role="Backend",
                post_date=date(2025, 11, 10),
            ),
            Placement(
                enrollment_no="00119051723",
                name="Aarav",
                branch="AI-DS",
                batch="2023-27",
                company="Alpha Tech",
                role="Frontend",
                post_date=date(2026, 2, 15),
            ),
            Placement(
                enrollment_no=None,
                name="Diya",
                branch="AI-ML",
                batch="2023-27",
                company="Alpha Tech",
                role=None,
                post_date=date(2026, 1, 20),
            ),
            # Same-offer count tie partner (3 offers) with company tiebreak test -> "Acme_50% Labs"
            Placement(
                enrollment_no=None,
                name="  vikas\t",
                branch="IIoT",
                batch="2021-25",
                company="Acme_50% Labs",
                role="QA",
                post_date=None,
            ),
            Placement(
                enrollment_no=None,
                name="VIKAS ",
                branch="IIoT",
                batch="2022-26",
                company="Acme_50% Labs",
                role="QA",
                post_date=date(2025, 9, 1),
            ),
            Placement(
                enrollment_no="00219051723",
                name="Meera",
                branch="A&R",
                batch="2022-26",
                company="Acme_50% Labs",
                role="Robotics",
                post_date=date(2025, 10, 5),
            ),
            # Company with only NULL batch and only NULL role and only NULL post_date
            Placement(
                enrollment_no="00319051723",
                name="Rohan",
                branch="AI-DS",
                batch=None,
                company="betaWorks",
                role=None,
                post_date=None,
            ),
        ]
    )
    db_session.commit()


def test_companies_aggregates_batches_array_and_tiebreak_order(db_session, make_client):
    _seed_companies_fixture(db_session)
    client = make_client()

    res = client.get("/api/companies")
    assert res.status_code == 200
    payload = res.json()
    assert payload["total"] == 3
    assert payload["limit"] == 25
    assert payload["offset"] == 0

    # Default sort is offers_count desc, deterministic company ASC tiebreak: Acme_50% Labs before Alpha Tech
    items = payload["items"]
    assert [c["company"] for c in items] == ["Acme_50% Labs", "Alpha Tech", "betaWorks"]

    acme, alpha, beta = items
    assert acme == {
        "company": "Acme_50% Labs",
        "offers_count": 3,
        "students_count": 2,  # normalized NULL-enrollment Vikas (2x) + enrolled Meera
        "roles_count": 2,     # distinct QA + Robotics
        "latest_post_date": "2025-10-05",
        "batches": ["2022-26", "2021-25"],  # distinct, newest first
    }
    assert alpha == {
        "company": "Alpha Tech",
        "offers_count": 3,
        "students_count": 2,
        "roles_count": 2,     # NULL role excluded
        "latest_post_date": "2026-02-15",
        "batches": ["2023-27", "2022-26"],
    }
    assert beta == {
        "company": "betaWorks",
        "offers_count": 1,
        "students_count": 1,
        "roles_count": 0,
        "latest_post_date": None,
        "batches": [],        # NULL batches excluded cleanly
    }


def test_companies_search_wildcard_escaping_and_batch_scoping(db_session, make_client):
    _seed_companies_fixture(db_session)
    client = make_client()

    # Literal '%' and '_' matching in company search
    res_pct = client.get("/api/companies", params={"q": "50%"})
    assert res_pct.status_code == 200
    assert [c["company"] for c in res_pct.json()["items"]] == ["Acme_50% Labs"]

    res_under = client.get("/api/companies", params={"q": "e_5"})
    assert res_under.status_code == 200
    assert [c["company"] for c in res_under.json()["items"]] == ["Acme_50% Labs"]

    # Non-matching literal wildcard must NOT match arbitrary characters
    res_nomatch = client.get("/api/companies", params={"q": "Alpha_Tech"})
    assert res_nomatch.status_code == 200
    assert res_nomatch.json()["items"] == []

    # Batch filter restricts every aggregate including offers, students, roles, date, and batches array
    res_batch = client.get("/api/companies", params={"batch": "2022-26"})
    assert res_batch.status_code == 200
    batch_items = {row["company"]: row for row in res_batch.json()["items"]}
    assert set(batch_items) == {"Acme_50% Labs", "Alpha Tech"}
    assert batch_items["Alpha Tech"] == {
        "company": "Alpha Tech",
        "offers_count": 1,
        "students_count": 1,
        "roles_count": 1,
        "latest_post_date": "2025-11-10",
        "batches": ["2022-26"],
    }
    assert batch_items["Acme_50% Labs"]["batches"] == ["2022-26"]
    assert batch_items["Acme_50% Labs"]["offers_count"] == 2
    assert batch_items["Acme_50% Labs"]["students_count"] == 2


def test_companies_sorting_pagination_and_validation(db_session, make_client):
    _seed_companies_fixture(db_session)
    client = make_client()

    # Case-insensitive company ascending sort using lower(btrim(company))
    res_alpha_asc = client.get("/api/companies", params={"sort": "company", "dir": "asc"})
    assert res_alpha_asc.status_code == 200
    assert [c["company"] for c in res_alpha_asc.json()["items"]] == [
        "Acme_50% Labs",
        "Alpha Tech",
        "betaWorks",
    ]

    # Latest post date desc places NULL post_date last
    res_date_desc = client.get("/api/companies", params={"sort": "latest_post_date", "dir": "desc"})
    assert res_date_desc.status_code == 200
    assert [c["company"] for c in res_date_desc.json()["items"]] == [
        "Alpha Tech",
        "Acme_50% Labs",
        "betaWorks",
    ]

    # Pagination returns disjoint pages and total matching companies before pagination
    p1 = client.get("/api/companies", params={"sort": "company", "dir": "asc", "limit": 2, "offset": 0})
    p2 = client.get("/api/companies", params={"sort": "company", "dir": "asc", "limit": 2, "offset": 2})
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["total"] == 3 and p2.json()["total"] == 3
    names_p1 = [c["company"] for c in p1.json()["items"]]
    names_p2 = [c["company"] for c in p2.json()["items"]]
    assert names_p1 == ["Acme_50% Labs", "Alpha Tech"]
    assert names_p2 == ["betaWorks"]

    # Boundary & enum validation
    assert client.get("/api/companies", params={"limit": 101}).status_code == 422
    assert client.get("/api/companies", params={"limit": 0}).status_code == 422
    assert client.get("/api/companies", params={"sort": "invalid_col"}).status_code == 422
    assert client.get("/api/companies", params={"dir": "up"}).status_code == 422


def test_companies_executes_exact_two_sql_queries_regardless_of_size(db_session, make_client):
    for idx in range(15):
        db_session.add(
            Placement(
                enrollment_no=f"0011905{idx:04d}",
                name=f"Student {idx}",
                branch="AI-DS",
                batch="2023-27",
                company=f"Company {idx:02d}",
                role="Engineer",
            )
        )
    db_session.commit()

    client = make_client()
    engine = db_session.get_bind()

    for page_limit in (5, 25):
        executed: list[str] = []

        def _capture(_conn, _cursor, statement, _params, _ctx, _many):
            executed.append(statement)

        event.listen(engine, "before_cursor_execute", _capture)
        try:
            res = client.get("/api/companies", params={"limit": page_limit, "offset": 0})
        finally:
            event.remove(engine, "before_cursor_execute", _capture)

        assert res.status_code == 200
        assert res.json()["total"] == 15
        assert len(executed) == 2
