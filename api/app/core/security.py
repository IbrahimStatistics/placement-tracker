"""Administrator authentication, HS256 JWT management, and login throttling."""

from __future__ import annotations

import hmac
import math
import threading
import time
from collections import defaultdict, deque

import jwt
from fastapi import Depends, HTTPException, Request

from app.core.config import Settings, get_settings

_JWT_ALGORITHM = "HS256"
_ADMIN_SUBJECT = "admin"
_MAX_FAILED_ATTEMPTS = 5
_THROTTLE_WINDOW_SECONDS = 300.0

_throttle_lock = threading.Lock()
_failed_attempts: dict[str, deque[float]] = defaultdict(deque)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Unauthorized",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _require_configured_secrets(settings: Settings) -> tuple[str, str]:
    admin_key = settings.admin_key.strip()
    token_secret = settings.token_secret.strip()
    if not admin_key or not token_secret:
        raise HTTPException(
            status_code=503,
            detail="Administrator authentication is not configured",
        )
    return admin_key, token_secret


def get_client_ip(request: Request) -> str:
    """Resolve direct client IP address for in-process login throttling."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def reset_login_throttle() -> None:
    """Clear tracked login failures (for automated test isolation)."""
    with _throttle_lock:
        _failed_attempts.clear()


def _prune_expired_attempts(entries: deque[float], now: float) -> None:
    cutoff = now - _THROTTLE_WINDOW_SECONDS
    while entries and entries[0] <= cutoff:
        entries.popleft()


def enforce_login_rate_limit(client_ip: str) -> None:
    """Raise HTTP 429 with Retry-After when failed attempts reach limit within window."""
    now = time.monotonic()
    with _throttle_lock:
        entries = _failed_attempts.get(client_ip)
        if not entries:
            return
        _prune_expired_attempts(entries, now)
        if len(entries) >= _MAX_FAILED_ATTEMPTS:
            retry_after = max(1, math.ceil((entries[0] + _THROTTLE_WINDOW_SECONDS) - now))
            raise HTTPException(
                status_code=429,
                detail="Too many failed login attempts. Try again later.",
                headers={"Retry-After": str(retry_after)},
            )


def record_failed_login(client_ip: str) -> None:
    """Record a failed login timestamp for the client IP."""
    now = time.monotonic()
    with _throttle_lock:
        entries = _failed_attempts[client_ip]
        _prune_expired_attempts(entries, now)
        entries.append(now)


def clear_login_failures(client_ip: str) -> None:
    """Reset failure counter after a successful login from the client IP."""
    with _throttle_lock:
        _failed_attempts.pop(client_ip, None)


def verify_admin_key(provided_key: str, settings: Settings) -> bool:
    """Verify submitted key in constant time; fail closed (503) if auth is unconfigured."""
    expected_key, _ = _require_configured_secrets(settings)
    if not provided_key:
        return False
    return hmac.compare_digest(provided_key, expected_key)


def create_admin_token(settings: Settings) -> tuple[str, int]:
    """Mint a signed HS256 JWT bearer token with iat, exp, and sub='admin'."""
    _, token_secret = _require_configured_secrets(settings)
    now = int(time.time())
    expires_in = settings.token_ttl_minutes * 60
    payload = {
        "sub": _ADMIN_SUBJECT,
        "iat": now,
        "exp": now + expires_in,
    }
    token = jwt.encode(payload, token_secret, algorithm=_JWT_ALGORITHM)
    return token, expires_in


def require_admin(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> str:
    """Verify exact Authorization: Bearer <jwt> header on every protected admin route."""
    _, token_secret = _require_configured_secrets(settings)
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise _unauthorized()

    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0] != "Bearer":
        raise _unauthorized()

    raw_token = parts[1].strip()
    if not raw_token:
        raise _unauthorized()

    try:
        payload = jwt.decode(
            raw_token,
            token_secret,
            algorithms=[_JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.InvalidTokenError as exc:
        raise _unauthorized() from exc

    if payload.get("sub") != _ADMIN_SUBJECT:
        raise _unauthorized()

    return _ADMIN_SUBJECT
