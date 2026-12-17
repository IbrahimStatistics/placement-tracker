"""Tests for Section 3 & 4 admin placements list, PATCH, DELETE, auth, and query count."""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import jwt
import pytest
from sqlalchemy import event, func, select

from app.models.placement import Placement
from app.services.student_identity import build_student_key

TEST_ADMIN_KEY = "test-admin-key"
TEST_TOKEN_SECRET = "test-token-secret-at-least-32-chars"


def _auth_headers(client) -> dict[str, str]:
    tok = client.post("/api/admin/login", json={"admin_key": TEST_ADMIN_KEY}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _seed_sample_rows(db_session) -> list[Placement]:
    base_time = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    rows = [
        Placement(
            enrollment_no="00119051723",
            name="  alice_50% zimmer ",
            branch="AI-ML",
            batch="2023-27",
            company="  zeta Systems ",
            role="Backend Engineer",
            compensation_raw="8 LPA",
            comp_min_lpa=Decimal("8.00"),
            comp_max_lpa=Decimal("8.00"),
            comp_period="annual",
            confidence="High",
            compensation_source="Notice",
            offer_type="Full-Time",
            post_date=date(2026, 12, 1),
            needs_check=False,
            created_at=base_time,
            updated_at=base_time + timedelta(minutes=1),
        ),
        Placement(
            enrollment_no=None,
            name="Bob NullEnr",
            branch="IIoT",
            batch="2023-27",
            company="Alpha Labs",
            role=None,
            compensation_raw="25K / month",
            comp_min_lpa=Decimal("3.00"),
            comp_max_lpa=Decimal("3.00"),
            comp_period="monthly",
            confidence="Low",
            post_date=None,
            needs_check=True,
            created_at=base_time,
            updated_at=base_time + timedelta(minutes=2),
        ),
        Placement(
            enrollment_no="00219051723",
            name="charlie brown",
            branch="AI-DS",
            batch="2022-26",
            company="beta Corp",
            role="Data Analyst",
            compensation_raw="12 - 15 LPA",
            comp_min_lpa=Decimal("12.00"),
            comp_max_lpa=Decimal("15.00"),
            comp_period="annual",
            post_date=date(2026, 12, 1),
            needs_check=False,
            created_at=base_time,
            updated_at=base_time + timedelta(minutes=3),
        ),
        Placement(
            enrollment_no="00319051723",
            name="David Park",
            branch=None,
            batch=None,
            company="Gamma Works",
            role="  associate SRE ",
            compensation_raw=None,
            comp_min_lpa=None,
            comp_max_lpa=None,
            comp_period="unknown",
            post_date=date(2026, 11, 15),
            needs_check=True,
            created_at=base_time,
            updated_at=base_time + timedelta(minutes=4),
        ),
    ]
    db_session.add_all(rows)
    db_session.commit()
    for row in rows:
        db_session.refresh(row)
    return rows


def test_admin_placement_routes_require_valid_auth(make_client, db_session):
    rows = _seed_sample_rows(db_session)
    target_id = rows[0].id
    client = make_client()

    now = int(time.time())
    expired_tok = jwt.encode(
        {"sub": "admin", "iat": now - 500, "exp": now - 5},
        TEST_TOKEN_SECRET,
        algorithm="HS256",
    )
    wrong_secret_tok = jwt.encode(
        {"sub": "admin", "iat": now, "exp": now + 600},
        "completely-different-secret-over-32-chars",
        algorithm="HS256",
    )

    bad_headers_list = [
        {},
        {"Authorization": "bearer invalid-scheme"},
        {"Authorization": "Basic abc123"},
        {"Authorization": f"Bearer {expired_tok}"},
        {"Authorization": f"Bearer {wrong_secret_tok}"},
    ]

    for hdrs in bad_headers_list:
        res_get = client.get("/api/admin/placements", headers=hdrs)
        assert res_get.status_code == 401
        assert res_get.headers.get("www-authenticate") == "Bearer"

        res_patch = client.patch(
            f"/api/admin/placements/{target_id}",
            headers=hdrs,
            json={"name": "Unauthorized Change"},
        )
        assert res_patch.status_code == 401
        assert res_patch.headers.get("www-authenticate") == "Bearer"

        res_del = client.delete(f"/api/admin/placements/{target_id}", headers=hdrs)
        assert res_del.status_code == 401
        assert res_del.headers.get("www-authenticate") == "Bearer"

    # Database remains untouched
    db_session.expire_all()
    assert db_session.get(Placement, target_id).name.strip() == "alice_50% zimmer"


def test_admin_list_filtering_sorting_pagination_and_student_key(make_client, db_session):
    rows = _seed_sample_rows(db_session)
    client = make_client()
    headers = _auth_headers(client)

    # Default limit=25, sort=updated_at desc, includes student_key & updated_at
    res = client.get("/api/admin/placements", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["limit"] == 25
    assert body["offset"] == 0
    assert body["total"] == 4
    assert [item["id"] for item in body["items"]] == [rows[3].id, rows[2].id, rows[1].id, rows[0].id]

    by_id = {item["id"]: item for item in body["items"]}
    assert by_id[rows[0].id]["student_key"] == build_student_key("00119051723", rows[0].name)
    assert by_id[rows[1].id]["student_key"] == "name:bob nullenr"
    assert "updated_at" in by_id[rows[0].id]
    assert "created_at" in by_id[rows[0].id]

    # Limit > 100 and invalid sort return 422
    assert client.get("/api/admin/placements?limit=101", headers=headers).status_code == 422
    assert client.get("/api/admin/placements?sort=evil_col", headers=headers).status_code == 422

    # Disjoint offset pagination & deterministic secondary id DESC sort on tie post_date=2026-12-01
    p1 = client.get("/api/admin/placements?sort=post_date&dir=desc&limit=2&offset=0", headers=headers).json()
    p2 = client.get("/api/admin/placements?sort=post_date&dir=desc&limit=2&offset=2", headers=headers).json()
    assert [x["id"] for x in p1["items"] + p2["items"]] == [
        rows[2].id,  # 2026-12-01, higher id
        rows[0].id,  # 2026-12-01, lower id
        rows[3].id,  # 2026-11-15
        rows[1].id,  # NULL post_date -> nulls last in desc
    ]
    # NULLS LAST also in ascending order
    p_asc = client.get("/api/admin/placements?sort=post_date&dir=asc", headers=headers).json()
    assert p_asc["items"][-1]["id"] == rows[1].id
    assert [x["id"] for x in p_asc["items"]] == [rows[3].id, rows[2].id, rows[0].id, rows[1].id]

    # Case-insensitive expression sorts for name, company, role
    by_name = client.get("/api/admin/placements?sort=name&dir=asc", headers=headers).json()
    assert [x["id"] for x in by_name["items"]] == [rows[0].id, rows[1].id, rows[2].id, rows[3].id]

    by_company = client.get("/api/admin/placements?sort=company&dir=asc", headers=headers).json()
    assert [x["id"] for x in by_company["items"]] == [rows[1].id, rows[2].id, rows[3].id, rows[0].id]

    by_role_desc = client.get("/api/admin/placements?sort=role&dir=desc", headers=headers).json()
    assert [x["id"] for x in by_role_desc["items"]] == [rows[2].id, rows[0].id, rows[3].id, rows[1].id]

    # Wildcard escaping on q ('%' and '_') must match literally
    q_pct = client.get("/api/admin/placements?q=50%25", headers=headers).json()
    assert q_pct["total"] == 1
    assert q_pct["items"][0]["id"] == rows[0].id

    q_underscore = client.get("/api/admin/placements?q=alice_50", headers=headers).json()
    assert q_underscore["total"] == 1
    assert q_underscore["items"][0]["id"] == rows[0].id

    # Filters: batch, branch, company, needs_check
    f_batch = client.get("/api/admin/placements?batch=2023-27&needs_check=true", headers=headers).json()
    assert f_batch["total"] == 1
    assert f_batch["items"][0]["id"] == rows[1].id

    f_branch_comp = client.get(
        "/api/admin/placements?branch=AI-DS&company=beta+Corp", headers=headers
    ).json()
    assert f_branch_comp["total"] == 1
    assert f_branch_comp["items"][0]["id"] == rows[2].id


def test_admin_list_executes_exactly_two_sql_queries_no_n_plus_one(
    make_client, db_session, test_engine
):
    # Seed 30 rows to verify query count stays 2 across page sizes 5, 25, 100
    for i in range(30):
        db_session.add(
            Placement(
                enrollment_no=f"00119051{i:03d}",
                name=f"Student {i:02d}",
                branch="AI-ML",
                batch="2023-27",
                company=f"Company {i % 5}",
                role="Engineer",
            )
        )
    db_session.commit()

    client = make_client()
    headers = _auth_headers(client)

    statements: list[str] = []

    def _capture(_conn, _cursor, statement, _params, _ctx, _execmany):
        statements.append(statement)

    event.listen(test_engine, "before_cursor_execute", _capture)
    try:
        for page_size in (5, 25, 100):
            statements.clear()
            res = client.get(
                f"/api/admin/placements?limit={page_size}&q=Student&batch=2023-27",
                headers=headers,
            )
            assert res.status_code == 200
            assert len(statements) == 2
            assert "count(" in statements[0].lower()
            assert "select " in statements[1].lower()
    finally:
        event.remove(test_engine, "before_cursor_execute", _capture)


def test_patch_placement_all_fields_validation_padding_and_compensation(make_client, db_session):
    rows = _seed_sample_rows(db_session)
    target = rows[0]
    original_created_at = target.created_at
    original_updated_at = target.updated_at

    client = make_client()
    headers = _auth_headers(client)

    # Empty body & unknown/derived fields -> 422
    assert client.patch(f"/api/admin/placements/{target.id}", headers=headers, json={}).status_code == 422
    assert (
        client.patch(
            f"/api/admin/placements/{target.id}",
            headers=headers,
            json={"unknown_field": "x"},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/admin/placements/{target.id}",
            headers=headers,
            json={"comp_min_lpa": 99.0},
        ).status_code
        == 422
    )
    assert (
        client.patch(
            f"/api/admin/placements/{target.id}",
            headers=headers,
            json={"comp_max_lpa": 99.0},
        ).status_code
        == 422
    )

    # Invalid enrollment lengths/text -> 422 (with unchanged DB)
    for bad_enr in ("12345678", "123456789012", "ABC123456"):
        bad_res = client.patch(
            f"/api/admin/placements/{target.id}",
            headers=headers,
            json={"enrollment_no": bad_enr},
        )
        assert bad_res.status_code == 422

    # Invalid name, company, batch, date, length (CHECK/constraint prevented beforehand with 422)
    for bad_payload in (
        {"name": "   "},
        {"company": ""},
        {"batch": "2023"},
        {"post_date": "2026-02-31"},
        {"post_date": 12345},
        {"needs_check": "yes"},
        {"needs_check": None},
        {"name": "x" * 201},
    ):
        r = client.patch(
            f"/api/admin/placements/{target.id}",
            headers=headers,
            json=bad_payload,
        )
        assert r.status_code == 422

    # Confirm DB unchanged after invalid PATCH attempts
    db_session.expire_all()
    unchanged = db_session.get(Placement, target.id)
    assert unchanged.enrollment_no == "00119051723"
    assert unchanged.updated_at == original_updated_at

    # 9-digit enrollment padding & compensation recomputation (25K / month -> 3.00 monthly)
    patch1 = client.patch(
        f"/api/admin/placements/{target.id}",
        headers=headers,
        json={"enrollment_no": "119051724", "compensation_raw": "25K / month"},
    )
    assert patch1.status_code == 200
    d1 = patch1.json()
    assert d1["enrollment_no"] == "00119051724"
    assert d1["student_key"] == "enr:00119051724"
    assert d1["compensation_raw"] == "25K / month"
    assert d1["comp_min_lpa"] == 3.0
    assert d1["comp_max_lpa"] == 3.0
    assert d1["comp_period"] == "monthly"
    assert d1["created_at"] is not None
    assert datetime.fromisoformat(d1["created_at"]) == original_created_at
    assert datetime.fromisoformat(d1["updated_at"]) > original_updated_at

    # 10-digit padding and updating remaining editable fields individually / selectively
    patch2 = client.patch(
        f"/api/admin/placements/{target.id}",
        headers=headers,
        json={
            "enrollment_no": "0119051725",
            "name": "Alice Updated",
            "branch": "Cyber Security",
            "batch": "2024-28",
            "company": "New Acme Corp",
            "role": "Platform Engineer",
            "confidence": "Medium-High",
            "compensation_source": "Updated Mail",
            "offer_type": "Intern + FTE",
            "post_date": "2026-12-20",
            "needs_check": True,
        },
    )
    assert patch2.status_code == 200
    d2 = patch2.json()
    assert d2["enrollment_no"] == "00119051725"
    assert d2["name"] == "Alice Updated"
    assert d2["branch"] == "Cyber Security"
    assert d2["batch"] == "2024-28"
    assert d2["company"] == "New Acme Corp"
    assert d2["role"] == "Platform Engineer"
    assert d2["confidence"] == "Medium-High"
    assert d2["compensation_source"] == "Updated Mail"
    assert d2["offer_type"] == "Intern + FTE"
    assert d2["post_date"] == "2026-12-20"
    assert d2["needs_check"] is True
    # Compensation preserved when omitted from PATCH
    assert d2["compensation_raw"] == "25K / month"
    assert d2["comp_min_lpa"] == 3.0

    # Clearing needs_check back to false and nonexistent ID -> 404
    patch3 = client.patch(
        f"/api/admin/placements/{target.id}",
        headers=headers,
        json={"needs_check": False, "batch": None, "enrollment_no": ""},
    )
    assert patch3.status_code == 200
    assert patch3.json()["needs_check"] is False
    assert patch3.json()["batch"] is None
    assert patch3.json()["enrollment_no"] is None
    assert patch3.json()["student_key"] == "name:alice updated"

    assert client.patch("/api/admin/placements/999999", headers=headers, json={"needs_check": False}).status_code == 404


def test_delete_placement_hard_delete_and_404(make_client, db_session):
    rows = _seed_sample_rows(db_session)
    target_id = rows[0].id
    client = make_client()
    headers = _auth_headers(client)

    del1 = client.delete(f"/api/admin/placements/{target_id}", headers=headers)
    assert del1.status_code == 204
    assert del1.text == ""

    # Repeat delete -> 404
    del2 = client.delete(f"/api/admin/placements/{target_id}", headers=headers)
    assert del2.status_code == 404

    # Absent from list and database
    listed = client.get("/api/admin/placements", headers=headers).json()
    assert listed["total"] == 3
    assert all(item["id"] != target_id for item in listed["items"])
    db_session.expire_all()
    assert db_session.scalar(select(func.count(Placement.id))) == 3
