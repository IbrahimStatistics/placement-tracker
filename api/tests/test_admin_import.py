"""Tests for Section 5 Excel import pipeline, validation, duplicate detection, and rollback safety."""

from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from pathlib import Path

import openpyxl
import pytest
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError

from app.models.placement import Placement
from app.services.import_service import EXPECTED_HEADERS

REAL_WORKBOOK_PATH = (
    Path(__file__).resolve().parents[3] / "USARD Placements Import FINAL 17 Dec 2026.xlsx"
)
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _auth_headers(client, admin_key: str = "test-admin-key") -> dict[str, str]:
    tok = client.post("/api/admin/login", json={"admin_key": admin_key}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def _build_workbook_bytes(
    rows: list[list],
    headers: list[str] | None = None,
    sheet_name: str = "Placed students",
    extra_sheets: dict[str, list[list]] | None = None,
) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    if headers is not None:
        ws.append(headers)
    for row in rows:
        ws.append(row)
    if extra_sheets:
        for name, srows in extra_sheets.items():
            other = wb.create_sheet(title=name)
            for srow in srows:
                other.append(srow)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _valid_row(**overrides) -> list:
    base = {
        "enr": "00119051723",
        "name": "Asha Verma",
        "branch": "AI-ML",
        "batch": "2023-27",
        "company": "Acme Corp",
        "role": "Software Engineer",
        "comp": "8 LPA",
        "conf": "High",
        "source": "Placement Cell",
        "post_date": "15-07-2026",
    }
    base.update(overrides)
    return [
        base["enr"],
        base["name"],
        base["branch"],
        base["batch"],
        base["company"],
        base["role"],
        base["comp"],
        base["conf"],
        base["source"],
        base["post_date"],
    ]


def _post_import(client, headers, content: bytes, filename: str = "upload.xlsx", dry_run: str = "true", duplicates: str = "skip"):
    return client.post(
        "/api/admin/import",
        headers=headers,
        files={"file": (filename, content, XLSX_MIME)},
        data={"dry_run": dry_run, "duplicates": duplicates},
    )


def test_upload_file_type_size_corrupt_and_empty_checks(make_client, db_session):
    client = make_client()
    headers = _auth_headers(client)

    # Non-.xlsx -> 415
    assert _post_import(client, headers, b"a,b,c", filename="data.csv").status_code == 415

    # > 10 MB -> 413
    oversized = b"0" * (10 * 1024 * 1024 + 1)
    assert _post_import(client, headers, oversized, filename="huge.xlsx").status_code == 413

    # Corrupt .xlsx -> 422
    assert _post_import(client, headers, b"not-a-zip-archive", filename="corrupt.xlsx").status_code == 422

    # Header-only workbook with zero data rows -> 422
    no_rows = _build_workbook_bytes([], headers=EXPECTED_HEADERS)
    assert _post_import(client, headers, no_rows).status_code == 422
    assert db_session.scalar(select(func.count(Placement.id))) == 0


def test_strict_header_contract_variants(make_client, db_session):
    client = make_client()
    headers = _auth_headers(client)
    sample = [_valid_row()]

    cases = [
        # Renamed header
        ["Enrollment", *EXPECTED_HEADERS[1:]],
        # Missing column
        EXPECTED_HEADERS[:9],
        # Extra 11th column (e.g. Offer Type)
        [*EXPECTED_HEADERS, "Offer Type"],
        # Reordered columns
        [EXPECTED_HEADERS[1], EXPECTED_HEADERS[0], *EXPECTED_HEADERS[2:]],
    ]
    for bad_headers in cases:
        wb_bytes = _build_workbook_bytes(sample, headers=bad_headers)
        res = _post_import(client, headers, wb_bytes, dry_run="false")
        assert res.status_code == 422
        body = res.json()
        assert body["expected_headers"] == EXPECTED_HEADERS
        assert body["actual_headers"] == bad_headers

    assert db_session.scalar(select(func.count(Placement.id))) == 0


def test_worksheet_selection_trailing_and_midfile_blank_rows(make_client, db_session):
    client = make_client()
    headers = _auth_headers(client)

    wb_bytes = _build_workbook_bytes(
        [
            _valid_row(enr="00119051723", name="First Student"),
            [None] * 10,  # Middle blank row -> MUST report row error at row 3
            _valid_row(enr="00219051723", name="Second Student"),
            [None] * 10,  # Trailing blank row -> MUST be ignored
            ["", "", "", "", "", "", "", "", "", ""],  # Trailing blank row -> MUST be ignored
        ],
        headers=EXPECTED_HEADERS,
        sheet_name="Placed students",
        extra_sheets={"Summary": [["Wrong"]]},
    )

    # Dry-run catches mid-file blank row at row 3 while ignoring trailing blanks
    dry = _post_import(client, headers, wb_bytes, dry_run="true")
    assert dry.status_code == 200
    body = dry.json()
    assert body["total_rows"] == 3
    assert body["valid_rows"] == 2
    assert body["invalid_rows"] == 1
    assert body["errors"][0]["row"] == 3

    # dry_run=false refuses commit and returns 422 leaving DB empty
    blocked = _post_import(client, headers, wb_bytes, dry_run="false")
    assert blocked.status_code == 422
    assert db_session.scalar(select(func.count(Placement.id))) == 0


def test_field_rules_null_mapping_padding_dates_and_compensation(make_client, db_session):
    client = make_client()
    headers = _auth_headers(client)

    # 1. Valid NULL mappings, free-text branch, 9/10-digit padding, dates, and all 7 comp cases
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Placed students"
    ws.append(EXPECTED_HEADERS)

    rows = [
        # Row 2: 9-digit numeric Excel enrollment, new free-text branch, D-M-YYYY, 8 LPA
        [119051724, "Neha   Sharma", "Cyber Security", "2023-27", "Alpha  Corp", "Not stated", "8 LPA", "High", "-", "5-7-2026"],
        # Row 3: 10-digit enrollment, Not found nulls, native Excel date cell, 4.25 - 5.75 LPA
        ["0119051725", "John Doe", "Not found", "Not found", "Beta Corp", "Not found", "4.25 - 5.75 LPA", "None", "Not found", date(2026, 8, 12)],
        # Row 4: NULL enrollment, MM-YYYY approximated date, 25K / month, non-standard confidence warning
        ["Not found", "Priya Nair", "", "", "Gamma Corp", "Analyst", "25K / month", "Confirmed", "", "08-2026"],
        # Row 5: Unparseable non-missing compensation -> warning + needs_check=True + comp_period='unknown'
        ["00419051723", "Rohan Das", "IIoT", "2022-26", "Delta Corp", "Intern", "25 / month", "Medium", "Self", "15-09-2026"],
        # Row 6: Valid en dash annual range
        ["00519051723", "Meera Iyer", "AI-DS", "2021-25", "Epsilon Corp", "Dev", "3.0 \u2013 3.6 lpa", "Low", "Link", "10-10-2025"],
        # Row 7: Monthly stipend range
        ["00619051723", "Kabir Sen", "A&R", "2023-27", "Zeta Corp", "Intern", "3K - 21K / month", "Medium-High", "Mail", datetime(2026, 11, 20, 9, 30)],
        # Row 8: Missing placeholder "Not found" compensation -> no comp warning, needs_check stays False
        ["00719051723", "Tanya Rao", "AI-ML", "2023-27", "Eta Corp", "GET", "Not found", "Low-Medium", "Portal", "01-12-2026"],
    ]
    for r in rows:
        ws.append(r)

    buf = BytesIO()
    wb.save(buf)

    res = _post_import(client, headers, buf.getvalue(), dry_run="false")
    assert res.status_code == 200
    body = res.json()
    assert body["total_rows"] == 7
    assert body["valid_rows"] == 7
    assert body["invalid_rows"] == 0
    assert body["inserted_rows"] == 7
    assert body["date_approximated_rows"] == 1
    assert body["unparsed_compensation_rows"] == 1

    # Verify warnings for 9-digit padding, 10-digit padding, 25 / month, and non-standard confidence
    warn_msgs = [(w["row"], w["column"], w["value"], w["message"]) for w in body["warnings"]]
    assert any(r == 2 and c == "Enrollment No" and "119051724" in v and "00119051724" in m for r, c, v, m in warn_msgs)
    assert any(r == 3 and c == "Enrollment No" and "0119051725" in v and "00119051725" in m for r, c, v, m in warn_msgs)
    assert any(r == 4 and c == "Confidence" and v == "Confirmed" for r, c, v, _ in warn_msgs)
    assert any(r == 5 and c == "Expected Compensation" and v == "25 / month" for r, c, v, _ in warn_msgs)

    # Verify persisted DB rows directly
    stored = {
        row.name: row
        for row in db_session.scalars(select(Placement)).all()
    }
    assert stored["Neha Sharma"].enrollment_no == "00119051724"
    assert stored["Neha Sharma"].branch == "Cyber Security"
    assert stored["Neha Sharma"].company == "Alpha Corp"
    assert stored["Neha Sharma"].role is None
    assert stored["Neha Sharma"].compensation_source is None
    assert stored["Neha Sharma"].post_date == date(2026, 7, 5)
    assert stored["Neha Sharma"].needs_check is False

    assert stored["John Doe"].enrollment_no == "00119051725"
    assert stored["John Doe"].branch is None
    assert stored["John Doe"].batch is None
    assert stored["John Doe"].role is None
    assert stored["John Doe"].confidence is None
    assert stored["John Doe"].post_date == date(2026, 8, 12)
    assert float(stored["John Doe"].comp_min_lpa) == 4.25
    assert float(stored["John Doe"].comp_max_lpa) == 5.75
    assert stored["John Doe"].comp_period == "annual"
    assert stored["John Doe"].needs_check is False

    assert stored["Priya Nair"].enrollment_no is None
    assert stored["Priya Nair"].post_date == date(2026, 8, 1)
    assert stored["Priya Nair"].needs_check is True
    assert float(stored["Priya Nair"].comp_min_lpa) == 3.0
    assert stored["Priya Nair"].comp_period == "monthly"

    assert stored["Rohan Das"].compensation_raw == "25 / month"
    assert stored["Rohan Das"].comp_min_lpa is None
    assert stored["Rohan Das"].comp_period == "unknown"
    assert stored["Rohan Das"].needs_check is True

    assert float(stored["Meera Iyer"].comp_min_lpa) == 3.0
    assert float(stored["Meera Iyer"].comp_max_lpa) == 3.6
    assert stored["Meera Iyer"].comp_period == "annual"

    assert float(stored["Kabir Sen"].comp_min_lpa) == 0.36
    assert float(stored["Kabir Sen"].comp_max_lpa) == 2.52
    assert stored["Kabir Sen"].comp_period == "monthly"
    assert stored["Kabir Sen"].post_date == date(2026, 11, 20)

    assert stored["Tanya Rao"].compensation_raw == "Not found"
    assert stored["Tanya Rao"].comp_period == "unknown"
    assert stored["Tanya Rao"].needs_check is False


def test_row_validation_errors_and_200_error_cap(make_client, db_session):
    client = make_client()
    headers = _auth_headers(client)

    bad_rows = [
        _valid_row(enr="12345678"),         # Row 2: 8 digits (<9)
        _valid_row(enr="123456789012"),     # Row 3: 12 digits (>11)
        _valid_row(enr="0011905ABCD"),      # Row 4: non-numeric
        _valid_row(name="   "),             # Row 5: empty Name
        _valid_row(batch="2023"),           # Row 6: invalid Batch
        _valid_row(company=""),             # Row 7: empty Company
        _valid_row(post_date="31-02-2026"), # Row 8: invalid calendar date
        _valid_row(post_date="2026-07-15"), # Row 9: unsupported ISO string format
        _valid_row(post_date="13-2026"),    # Row 10: invalid month in MM-YYYY
        _valid_row(enr=0),                  # Row 11: numeric zero must not be treated as blank
    ]
    wb_bytes = _build_workbook_bytes(bad_rows, headers=EXPECTED_HEADERS)
    dry = _post_import(client, headers, wb_bytes, dry_run="true").json()

    assert dry["total_rows"] == 10
    assert dry["valid_rows"] == 0
    assert dry["invalid_rows"] == 10
    error_pairs = {(e["row"], e["column"]) for e in dry["errors"]}
    assert error_pairs == {
        (2, "Enrollment No"),
        (3, "Enrollment No"),
        (4, "Enrollment No"),
        (5, "Name"),
        (6, "Batch"),
        (7, "Company"),
        (8, "Post Date"),
        (9, "Post Date"),
        (10, "Post Date"),
        (11, "Enrollment No"),
    }

    # Verify >200 error cap with total_errors count intact
    many_bad = [_valid_row(batch="bad-batch") for _ in range(205)]
    cap_res = _post_import(
        client,
        headers,
        _build_workbook_bytes(many_bad, headers=EXPECTED_HEADERS),
        dry_run="false",
    )
    assert cap_res.status_code == 422
    cap_body = cap_res.json()
    assert cap_body["invalid_rows"] == 205
    assert cap_body["total_errors"] == 205
    assert len(cap_body["errors"]) == 200
    assert db_session.scalar(select(func.count(Placement.id))) == 0


def test_duplicate_detection_skip_include_and_infile(make_client, db_session):
    client = make_client()
    headers = _auth_headers(client)

    seed_row = _valid_row(enr="00119051723", name="Asha Verma", company="Acme Corp", role="SDE", post_date="15-07-2026")
    in_file_dup = _valid_row(enr="00119051723", name="ASHA VERMA", company="  acme corp ", role="sde", post_date="15-07-2026")
    diff_date = _valid_row(enr="00119051723", name="Asha Verma", company="Acme Corp", role="SDE", post_date="16-07-2026")
    diff_role = _valid_row(enr="00119051723", name="Asha Verma", company="Acme Corp", role="Analyst", post_date="15-07-2026")

    wb1 = _build_workbook_bytes([seed_row, in_file_dup, diff_date, diff_role], headers=EXPECTED_HEADERS)

    # First import (duplicates=skip): inserts 3 rows and skips row 3 (in_file duplicate)
    imp1 = _post_import(client, headers, wb1, dry_run="false", duplicates="skip")
    assert imp1.status_code == 200
    b1 = imp1.json()
    assert b1["total_rows"] == 4
    assert b1["duplicate_rows"] == 1
    assert b1["inserted_rows"] == 3
    assert b1["skipped_duplicate_rows"] == 1
    assert b1["duplicates"][0]["in_file"] is True
    assert b1["duplicates"][0]["existing_id"] is None

    # Repeat same workbook with duplicates=skip: 0 inserted, all 4 flagged as duplicates matching DB
    imp2 = _post_import(client, headers, wb1, dry_run="false", duplicates="skip")
    assert imp2.status_code == 200
    b2 = imp2.json()
    assert b2["inserted_rows"] == 0
    assert b2["skipped_duplicate_rows"] == 4
    assert all(d["in_file"] is False and d["existing_id"] is not None for d in b2["duplicates"][:1])

    # Re-upload with duplicates=include: inserts duplicates cleanly and states so in message
    imp3 = _post_import(client, headers, wb1, dry_run="false", duplicates="include")
    assert imp3.status_code == 200
    b3 = imp3.json()
    assert b3["duplicates_mode"] == "include"
    assert b3["inserted_rows"] == 4
    assert b3["skipped_duplicate_rows"] == 0
    assert "duplicates were included" in b3["message"].lower()
    assert db_session.scalar(select(func.count(Placement.id))) == 7


def test_real_295_row_workbook_first_and_repeat_import(make_client, db_session):
    assert REAL_WORKBOOK_PATH.exists(), f"Missing real workbook at {REAL_WORKBOOK_PATH}"
    wb_bytes = REAL_WORKBOOK_PATH.read_bytes()

    client = make_client()
    headers = _auth_headers(client)

    # 1. Dry-run performs zero DB writes and inspects all 295 rows
    dry_res = _post_import(client, headers, wb_bytes, filename=REAL_WORKBOOK_PATH.name, dry_run="true")
    assert dry_res.status_code == 200
    dry = dry_res.json()
    assert dry["total_rows"] == 295
    assert dry["valid_rows"] == 295
    assert dry["invalid_rows"] == 0
    assert dry["duplicate_rows"] == 0
    assert dry["insertable_rows"] == 295
    assert dry["inserted_rows"] == 0
    assert dry["date_approximated_rows"] == 42
    assert dry["unparsed_compensation_rows"] == 0
    assert len(dry["preview"]) == 50
    assert db_session.scalar(select(func.count(Placement.id))) == 0

    # 2. Actual import commits all 295 rows in one transaction
    commit_res = _post_import(client, headers, wb_bytes, filename=REAL_WORKBOOK_PATH.name, dry_run="false")
    assert commit_res.status_code == 200
    committed = commit_res.json()
    assert committed["total_rows"] == 295
    assert committed["inserted_rows"] == 295
    assert committed["skipped_duplicate_rows"] == 0
    assert committed["invalid_rows"] == 0
    assert db_session.scalar(select(func.count(Placement.id))) == 295

    # 3. Second dry-run & commit skip all 295 and insert 0
    repeat_dry = _post_import(client, headers, wb_bytes, filename=REAL_WORKBOOK_PATH.name, dry_run="true").json()
    assert repeat_dry["duplicate_rows"] == 295
    assert repeat_dry["insertable_rows"] == 0

    repeat_commit = _post_import(client, headers, wb_bytes, filename=REAL_WORKBOOK_PATH.name, dry_run="false").json()
    assert repeat_commit["inserted_rows"] == 0
    assert repeat_commit["skipped_duplicate_rows"] == 295
    assert db_session.scalar(select(func.count(Placement.id))) == 295


def test_import_transaction_rollback_on_insert_failure(make_client, db_session, monkeypatch):
    client = make_client()
    headers = _auth_headers(client)

    # Seed one pre-existing record to ensure prior data stays intact after rollback
    db_session.add(
        Placement(
            enrollment_no="99999999999",
            name="Existing Student",
            company="Existing Co",
        )
    )
    db_session.commit()

    # Force a DB CHECK constraint failure during bulk insert of row 2 while row 1 would succeed
    import app.services.import_service as import_mod

    orig_to_insert = import_mod._to_insert_dict

    def _corrupt_second_row(cand):
        payload = orig_to_insert(cand)
        if payload["name"] == "Trigger Fail":
            payload["comp_period"] = "weekly"  # Violates ck_placements_comp_period CHECK constraint
        return payload

    monkeypatch.setattr(import_mod, "_to_insert_dict", _corrupt_second_row)

    wb_bytes = _build_workbook_bytes(
        [
            _valid_row(enr="00119051723", name="Should Roll Back"),
            _valid_row(enr="00219051723", name="Trigger Fail"),
        ],
        headers=EXPECTED_HEADERS,
    )
    res = _post_import(client, headers, wb_bytes, dry_run="false")
    assert res.status_code == 500
    assert "rolled back" in res.json()["detail"].lower()
    assert "nothing was written" in res.json()["detail"].lower()

    db_session.expire_all()
    assert db_session.scalar(select(func.count(Placement.id))) == 1


def test_import_query_count_bounded_no_n_plus_one(make_client, test_engine):
    """Verify dry-run issues 1 query and commit issues a bounded fixed statement count regardless of row count."""
    wb_bytes = REAL_WORKBOOK_PATH.read_bytes()
    client = make_client()
    headers = _auth_headers(client)

    statements: list[str] = []

    def _capture(_conn, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement)

    event.listen(test_engine, "before_cursor_execute", _capture)
    try:
        statements.clear()
        dry_res = _post_import(
            client, headers, wb_bytes, filename=REAL_WORKBOOK_PATH.name, dry_run="true"
        )
        assert dry_res.status_code == 200
        dry_sql_count = len(statements)
        assert dry_sql_count == 1  # Strictly ONE duplicate-check SELECT for all 295 rows

        statements.clear()
        commit_res = _post_import(
            client, headers, wb_bytes, filename=REAL_WORKBOOK_PATH.name, dry_run="false"
        )
        assert commit_res.status_code == 200
        # pg_advisory_xact_lock + 1 duplicate SELECT + 1 bulk INSERT (executemany) = 3 statements
        assert len(statements) <= 3
    finally:
        event.remove(test_engine, "before_cursor_execute", _capture)
