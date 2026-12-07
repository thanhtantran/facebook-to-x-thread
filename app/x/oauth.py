"""OAuth 2.0 Authorization Code + PKCE cho X, và lưu token đã mã hoá."""

from __future__ import annotations

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx

AUTHORIZE_URL = "https://x.com/i/oauth2/authorize"
TOKEN_URL = "https://api.x.com/2/oauth2/token"

SCOPES = ("tweet.read", "tweet.write", "users.read", "offline.access")


@dataclass
class OAuthTokens:
    access_token: str
    refresh_token: str | None
    expires_at: datetime | None
    scope: str | None
    token_type: str = "bearer"

    def is_expiring(self, margin_seconds: int = 300) -> bool:
        if self.expires_at is None:
            return False
        return self.expires_at - datetime.now(UTC) < timedelta(seconds=margin_seconds)


def generate_pkce() -> tuple[str, str]:
    """Trả về (code_verifier, code_challenge) theo S256."""
    verifier = secrets.token_urlsafe(64)[:96]
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def build_authorize_url(
    client_id: str, redirect_uri: str, state: str, code_challenge: str
) -> str:
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": " ".join(SCOPES),
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTHORIZE_URL}?{httpx.QueryParams(params)}"


def _parse_token_response(payload: dict) -> OAuthTokens:
    expires_in = payload.get("expires_in")
    expires_at = (
        datetime.now(UTC) + timedelta(seconds=int(expires_in))
        if expires_in
        else None
    )
    return OAuthTokens(
        access_token=payload["access_token"],
        refresh_token=payload.get("refresh_token"),
        expires_at=expires_at,
        scope=payload.get("scope"),
        token_type=payload.get("token_type", "bearer"),
    )


async def exchange_code(
    *, client_id: str, client_secret: str, code: str, redirect_uri: str, code_verifier: str
) -> OAuthTokens:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "client_id": client_id,
    }
    auth = (client_id, client_secret) if client_secret else None
    async with httpx.AsyncClient(timeout=20.0) as client:
        response = await client.post(TOKEN_URL, data=data, auth=auth)
    if response.status_code != 200:
        raise RuntimeError(f"Đổi code thất bại ({response.status_code}): {response.text[:200]}")
    return _parse_token_response(response.json())


def exchange_code_sync(
    *, client_id: str, client_secret: str, code: str, redirect_uri: str, code_verifier: str
) -> OAuthTokens:
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "client_id": client_id,
    }
    auth = (client_id, client_secret) if client_secret else None
    with httpx.Client(timeout=20.0) as client:
        response = client.post(TOKEN_URL, data=data, auth=auth)
    if response.status_code != 200:
        raise RuntimeError(f"Đổi code thất bại ({response.status_code}): {response.text[:200]}")
    return _parse_token_response(response.json())


def refresh_tokens_sync(*, client_id: str, client_secret: str, refresh_token: str) -> OAuthTokens:
    data = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
    }
    auth = (client_id, client_secret) if client_secret else None
    with httpx.Client(timeout=20.0) as client:
        response = client.post(TOKEN_URL, data=data, auth=auth)
    if response.status_code != 200:
        raise RuntimeError(
            f"Refresh token thất bại ({response.status_code}): {response.text[:200]}"
        )
    return _parse_token_response(response.json())


def epoch_to_datetime(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, tz=UTC)


def now_ts() -> float:
    return time.time()
