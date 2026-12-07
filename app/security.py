"""Mật khẩu (scrypt) và phiên đăng nhập single-user.

Ghi chú định dạng: dùng dấu `:` phân tách thay vì `$` để giá trị trong .env
không bị Docker Compose/shell hiểu nhầm là biến môi trường (`$16384`).

Ghi chú thuật toán: spec gợi ý Argon2id hoặc bcrypt. scrypt có trong stdlib
(`hashlib.scrypt`), cùng họ KDF chống brute-force, nên không cần thêm
dependency; tham số ở đây tương đương ~16 MB bộ nhớ mỗi lần băm.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict, deque

from fastapi import Request

SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
_SCRYPT_MAXMEM = 64 * 1024 * 1024

LOGIN_WINDOW_SECONDS = 300
LOGIN_MAX_ATTEMPTS = 8
_attempts: dict[str, deque[float]] = defaultdict(deque)


class NotAuthenticated(Exception):
    """Chưa đăng nhập."""


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(value: str) -> bytes:
    return base64.b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Mật khẩu rỗng")
    salt = os.urandom(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=SCRYPT_N,
        r=SCRYPT_R,
        p=SCRYPT_P,
        dklen=32,
        maxmem=_SCRYPT_MAXMEM,
    )
    return f"scrypt:{SCRYPT_N}:{SCRYPT_R}:{SCRYPT_P}:{_b64(salt)}:{_b64(derived)}"


def verify_password(password: str, stored: str) -> bool:
    if not stored or not stored.startswith("scrypt:"):
        return False
    try:
        _, n, r, p, salt_b64, hash_b64 = stored.split(":")
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=_unb64(salt_b64),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(_unb64(hash_b64)),
            maxmem=_SCRYPT_MAXMEM,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derived, _unb64(hash_b64))


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def login_allowed(request: Request) -> bool:
    key = _client_key(request)
    now = time.monotonic()
    bucket = _attempts[key]
    while bucket and now - bucket[0] > LOGIN_WINDOW_SECONDS:
        bucket.popleft()
    return len(bucket) < LOGIN_MAX_ATTEMPTS


def record_login_attempt(request: Request) -> None:
    _attempts[_client_key(request)].append(time.monotonic())


def reset_login_attempts() -> None:
    _attempts.clear()


def sign_in(request: Request, username: str) -> None:
    request.session.clear()
    request.session["user"] = username
    request.session["csrf"] = secrets.token_urlsafe(24)


def sign_out(request: Request) -> None:
    request.session.clear()


def current_user(request: Request) -> str | None:
    return request.session.get("user")


def require_user(request: Request) -> str:
    user = request.session.get("user")
    if not user:
        raise NotAuthenticated()
    return user


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(24)
        request.session["csrf"] = token
    return token


def verify_csrf(request: Request, submitted: str | None) -> bool:
    expected = request.session.get("csrf")
    if not expected or not submitted:
        return False
    return hmac.compare_digest(expected, submitted)
