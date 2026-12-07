"""Lưu và làm mới token của tài khoản X."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.crypto import get_cipher
from app.models import SocialAccount, utcnow
from app.x.client import XClient
from app.x.oauth import OAuthTokens, refresh_tokens_sync

log = logging.getLogger(__name__)


class AccountError(RuntimeError):
    """Chưa kết nối X hoặc token không dùng được."""


def get_account(session: Session) -> SocialAccount | None:
    return session.scalars(
        select(SocialAccount).where(SocialAccount.platform == "x").limit(1)
    ).first()


def save_tokens(
    session: Session, *, tokens: OAuthTokens, account_id: str, username: str
) -> SocialAccount:
    cipher = get_cipher()
    account = get_account(session)
    if account is None:
        account = SocialAccount(
            platform="x",
            account_id=account_id,
            username=username,
            access_token="",
        )
        session.add(account)
    account.account_id = account_id
    account.username = username
    account.access_token = cipher.encrypt(tokens.access_token)
    if tokens.refresh_token:
        account.refresh_token = cipher.encrypt(tokens.refresh_token)
    account.token_scopes = tokens.scope
    account.token_expires_at = tokens.expires_at
    account.last_refreshed_at = utcnow()
    account.connected_at = account.connected_at or utcnow()
    session.commit()
    return account


def disconnect(session: Session) -> None:
    account = get_account(session)
    if account is not None:
        session.delete(account)
        session.commit()


def _expired(account: SocialAccount) -> bool:
    if account.token_expires_at is None:
        return False
    expires = account.token_expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    return expires <= datetime.now(UTC)


def access_token(session: Session) -> str:
    """Trả access token hợp lệ, tự refresh khi cần."""
    account = get_account(session)
    if account is None:
        raise AccountError("Chưa kết nối tài khoản X")
    cipher = get_cipher()
    if _expired(account):
        if not account.refresh_token:
            raise AccountError("Token đã hết hạn và không có refresh token — kết nối lại X")
        try:
            refreshed = refresh_tokens_sync(
                client_id=settings.x_client_id,
                client_secret=settings.x_client_secret,
                refresh_token=cipher.decrypt(account.refresh_token),
            )
        except Exception as exc:
            raise AccountError(f"Không refresh được token X: {exc}") from exc
        account.access_token = cipher.encrypt(refreshed.access_token)
        if refreshed.refresh_token:
            account.refresh_token = cipher.encrypt(refreshed.refresh_token)
        account.token_expires_at = refreshed.expires_at
        account.last_refreshed_at = utcnow()
        if refreshed.scope:
            account.token_scopes = refreshed.scope
        session.commit()
        log.info("Đã refresh token X cho %s", account.username)
    return cipher.decrypt(account.access_token)


def connection_status(session: Session) -> dict:
    if settings.x_backend == "twitter_cli":
        problems = settings.cli_problems()
        return {"backend": "twitter_cli", "connected": not problems,
                "username": settings.twitter_username or None,
                "account_id": None, "identity_verified": False,
                "problems": problems}
    account = get_account(session)
    return {"backend": settings.x_backend, "connected": account is not None,
            "username": account.username if account else None,
            "account_id": account.account_id if account else None,
            "identity_verified": account is not None, "problems": []}


def build_client(session: Session):
    if settings.x_backend == "twitter_cli":
        from app.x.client import XRequestError
        from app.x.twitter_cli import TwitterCLIClient
        try:
            return TwitterCLIClient(settings), settings.twitter_username
        except XRequestError as exc:
            raise AccountError(str(exc)) from None
    if settings.x_backend != "api":
        raise AccountError("X_BACKEND must be api or twitter_cli")
    account = get_account(session)
    if account is None:
        raise AccountError("Chưa kết nối tài khoản X")
    token = access_token(session)
    return XClient(token), account.account_id
