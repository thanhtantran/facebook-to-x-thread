"""Mã hoá token ở trạng thái nghỉ (AES-256-GCM)."""

from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings


class DecryptionError(RuntimeError):
    """Không giải mã được — sai khoá hoặc dữ liệu bị sửa."""


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class TokenCipher:
    """AES-GCM: mỗi lần mã hoá dùng nonce ngẫu nhiên 12 byte."""

    def __init__(self, key: bytes) -> None:
        if len(key) != 32:
            raise ValueError("Khoá phải dài 32 byte")
        self._aead = AESGCM(key)

    def encrypt(self, plaintext: str) -> str:
        nonce = os.urandom(12)
        sealed = self._aead.encrypt(nonce, plaintext.encode("utf-8"), None)
        return _b64encode(nonce + sealed)

    def decrypt(self, blob: str) -> str:
        try:
            raw = _b64decode(blob)
            nonce, sealed = raw[:12], raw[12:]
            return self._aead.decrypt(nonce, sealed, None).decode("utf-8")
        except Exception as exc:
            raise DecryptionError(
                "Không giải mã được token — kiểm tra ENCRYPTION_KEY có bị đổi không"
            ) from exc


_cached: TokenCipher | None = None


def get_cipher() -> TokenCipher:
    global _cached
    if _cached is None:
        _cached = TokenCipher(settings.encryption_key_bytes())
    return _cached
