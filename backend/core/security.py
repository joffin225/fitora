"""Access control.

Personal machine: nothing required. As soon as FITORA_UI_PASSWORD or FITORA_API_KEY is set (any shared or online
deployment), every API call needs either the signed HttpOnly session cookie (web app, after signing in) or an
`X-API-Key` header (scripts).
"""
from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict, deque

from fastapi import Header, Request

from backend.core.config import get_settings
from backend.core.errors import AppError

COOKIE = "fitora_session"
_failed: dict[str, deque] = defaultdict(deque)


def auth_required() -> bool:
    a = get_settings().app
    return bool(a.ui_password or a.api_key)


def _secret() -> bytes:
    a = get_settings().app
    if a.session_secret:
        return a.session_secret.encode()
    return hashlib.sha256(f"fitora|{a.ui_password}|{a.api_key}".encode()).digest()


def make_token(now: float | None = None) -> tuple[str, int]:
    max_age = int(get_settings().app.session_days) * 86400
    exp = int((now or time.time()) + max_age)
    sig = hmac.new(_secret(), f"v1.{exp}".encode(), hashlib.sha256).hexdigest()
    return f"v1.{exp}.{sig}", max_age


def token_valid(token: str | None) -> bool:
    if not token:
        return False
    try:
        ver, exp, sig = token.split(".")
        if ver != "v1" or int(exp) < time.time():
            return False
    except ValueError:
        return False
    good = hmac.new(_secret(), f"v1.{exp}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, good)


def check_password(password: str) -> bool:
    a = get_settings().app
    return any(hmac.compare_digest(password.encode(), c.encode()) for c in (a.ui_password, a.api_key) if c)


def throttle(ip: str) -> None:
    q, now = _failed[ip], time.time()
    while q and q[0] < now - 300:
        q.popleft()
    if len(q) >= 10:
        raise AppError("Too many failed sign-in attempts. Wait a few minutes and try again.",
                       code="too_many_attempts", status_code=429)


def record_failure(ip: str) -> None:
    _failed[ip].append(time.time())


def is_authenticated(request: Request, x_api_key: str | None = None) -> bool:
    if not auth_required():
        return True
    key = get_settings().app.api_key
    if key and x_api_key and hmac.compare_digest(x_api_key, key):
        return True
    return token_valid(request.cookies.get(COOKIE))


def require_auth(request: Request, x_api_key: str | None = Header(default=None)) -> None:
    if not is_authenticated(request, x_api_key):
        raise AppError("Sign in first (or send a valid X-API-Key header)", code="unauthorized", status_code=401)
