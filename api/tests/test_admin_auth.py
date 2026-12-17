"""Tests for Section 3 & Section 4 admin configuration, JWT security, login throttling, and require_admin."""

from __future__ import annotations

import logging
import time
from io import BytesIO

import jwt
import openpyxl
import pytest
from pydantic import ValidationError

from app.core.config import Settings

TEST_ADMIN_KEY = "test-admin-key"
TEST_TOKEN_SECRET = "test-token-secret-at-least-32-chars"


def _minimal_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Placed students"
    ws.append(
        [
            "Enrollment No",
            "Name",
            "Branch",
            "Batch",
            "Company",
            "Role",
            "Expected Compensation",
            "Confidence",
            "Compensation Source",
            "Post Date",
        ]
    )
    ws.append(
        [
            "00119051723",
            "Aarav Mehta",
            "AI-ML",
            "2023-27",
            "Acme Tech",
            "Software Engineer",
            "8 LPA",
            "High",
            "Notice",
            "15-07-2026",
        ]
    )
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_production_settings_validate_admin_secrets():
    with pytest.raises(ValidationError):
        Settings(
            env="production",
            cors_origins="https://app.netlify.app",
            admin_key="",
            token_secret="x" * 32,
        )

    with pytest.raises(ValidationError):
        Settings(
            env="production",
            cors_origins="https://app.netlify.app",
            admin_key="replace-with-strong-admin-key",
            token_secret="x" * 32,
        )

    with pytest.raises(ValidationError):
        Settings(
            env="production",
            cors_origins="https://app.netlify.app",
            admin_key="real-strong-admin-key",
            token_secret="short-secret",
        )

    with pytest.raises(ValidationError):
        Settings(
            env="production",
            cors_origins="https://app.netlify.app",
            admin_key="real-strong-admin-key",
            token_secret="replace-with-at-least-32-character-random-secret",
        )

    ok = Settings(
        env="production",
        cors_origins="https://app.netlify.app",
        admin_key="real-strong-admin-key",
        token_secret="a-real-random-token-secret-over-32-bytes",
    )
    assert ok.token_ttl_minutes == 60


def test_admin_endpoints_return_503_when_auth_unconfigured(make_client):
    client = make_client(admin_key="", token_secret="")

    login_res = client.post("/api/admin/login", json={"admin_key": "anything"})
    assert login_res.status_code == 503

    imp_res = client.post(
        "/api/admin/import",
        headers={"Authorization": "Bearer any.jwt.token"},
        files={
            "file": (
                "sample.xlsx",
                _minimal_xlsx_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"dry_run": "true"},
    )
    assert imp_res.status_code == 503


def test_admin_login_responses_and_ip_throttle(make_client, caplog):
    caplog.set_level(logging.DEBUG)
    client = make_client(admin_key="super-secret-admin-key-2026", token_ttl_minutes=45)

    # Missing field and non-string field -> 422
    assert client.post("/api/admin/login", json={}).status_code == 422
    assert client.post("/api/admin/login", json={"admin_key": 12345}).status_code == 422

    # Valid login returns signed JWT without leaking admin_key
    ok_res = client.post("/api/admin/login", json={"admin_key": "super-secret-admin-key-2026"})
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 45 * 60
    assert "super-secret-admin-key-2026" not in ok_res.text

    claims = jwt.decode(body["access_token"], TEST_TOKEN_SECRET, algorithms=["HS256"])
    assert claims["sub"] == "admin"
    assert claims["exp"] - claims["iat"] == 45 * 60

    # Wrong key -> 401 with WWW-Authenticate: Bearer, then 429 after 5 failed attempts in 5 min
    for _ in range(5):
        bad = client.post("/api/admin/login", json={"admin_key": "wrong-key-999"})
        assert bad.status_code == 401
        assert bad.headers.get("www-authenticate") == "Bearer"
        assert "wrong-key-999" not in bad.text

    throttled = client.post("/api/admin/login", json={"admin_key": "super-secret-admin-key-2026"})
    assert throttled.status_code == 429
    assert int(throttled.headers["Retry-After"]) >= 1

    # Confirm secrets never entered logs
    joined_logs = "\n".join(r.getMessage() for r in caplog.records)
    assert "super-secret-admin-key-2026" not in joined_logs
    assert "wrong-key-999" not in joined_logs
    assert TEST_TOKEN_SECRET not in joined_logs


def test_require_admin_rejects_all_invalid_token_forms(make_client):
    client = make_client()
    xlsx_payload = _minimal_xlsx_bytes()

    def _call_import(headers: dict[str, str]):
        return client.post(
            "/api/admin/import",
            headers=headers,
            files={
                "file": (
                    "test.xlsx",
                    xlsx_payload,
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
            data={"dry_run": "true"},
        )

    # 1. Missing Authorization header
    no_auth = _call_import({})
    assert no_auth.status_code == 401
    assert no_auth.headers.get("www-authenticate") == "Bearer"

    # 2. Malformed headers / wrong scheme (even lowercase bearer must fail exact scheme check)
    for bad_header in (
        "Token abc",
        "Basic dXNlcjpwYXNz",
        "bearer valid",
        "Bearer",
        "Bearer    ",
        "Bearer not-a-jwt",
    ):
        res = _call_import({"Authorization": bad_header})
        assert res.status_code == 401
        assert res.headers.get("www-authenticate") == "Bearer"

    # 3. Expired token
    now = int(time.time())
    expired_tok = jwt.encode(
        {"sub": "admin", "iat": now - 400, "exp": now - 10},
        TEST_TOKEN_SECRET,
        algorithm="HS256",
    )
    assert _call_import({"Authorization": f"Bearer {expired_tok}"}).status_code == 401

    # 4. Signed with a different secret
    wrong_secret_tok = jwt.encode(
        {"sub": "admin", "iat": now, "exp": now + 600},
        "wrong-secret-at-least-32-characters-long",
        algorithm="HS256",
    )
    assert _call_import({"Authorization": f"Bearer {wrong_secret_tok}"}).status_code == 401

    # 5. Unsigned alg=none token
    none_tok = jwt.encode(
        {"sub": "admin", "iat": now, "exp": now + 600},
        "",
        algorithm="none",
    )
    assert _call_import({"Authorization": f"Bearer {none_tok}"}).status_code == 401

    # 6. Disallowed algorithm HS512 even with valid-length secret
    hs512_tok = jwt.encode(
        {"sub": "admin", "iat": now, "exp": now + 600},
        TEST_TOKEN_SECRET * 2,
        algorithm="HS512",
    )
    assert _call_import({"Authorization": f"Bearer {hs512_tok}"}).status_code == 401

    # 7. Missing or non-admin sub claim
    wrong_sub_tok = jwt.encode(
        {"sub": "viewer", "iat": now, "exp": now + 600},
        TEST_TOKEN_SECRET,
        algorithm="HS256",
    )
    assert _call_import({"Authorization": f"Bearer {wrong_sub_tok}"}).status_code == 401

    # 8. Valid login token succeeds
    login_tok = client.post("/api/admin/login", json={"admin_key": TEST_ADMIN_KEY}).json()[
        "access_token"
    ]
    ok_res = _call_import({"Authorization": f"Bearer {login_tok}"})
    assert ok_res.status_code == 200
