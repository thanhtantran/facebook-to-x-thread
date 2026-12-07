"""Chuẩn hoá văn bản nguồn trước khi chia thread."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.splitter.counter import find_urls

_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TRAILING_SPACE_RE = re.compile(r"[ \t]+$", re.MULTILINE)
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")

#: Tham số tracking của Facebook/Google — bỏ đi cho sạch, không ảnh hưởng nội dung.
_TRACKING_PREFIXES = ("utm_", "fbclid", "gclid", "mc_cid", "mc_eid", "__cft__", "__tn__")


def normalize(text: str) -> str:
    """Chuẩn hoá nhưng KHÔNG đổi nghĩa: NFC, xuống dòng, khoảng trắng."""
    if text is None:
        raise ValueError("Nội dung rỗng")
    out = unicodedata.normalize("NFC", text)
    out = out.replace("\r\n", "\n").replace("\r", "\n")
    out = _CONTROL_RE.sub("", out)
    out = _TRAILING_SPACE_RE.sub("", out)
    out = _MULTI_SPACE_RE.sub(" ", out)
    out = _MULTI_NEWLINE_RE.sub("\n\n", out)
    return out.strip()


def _strip_tracking(url: str) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return url
    if not parts.query:
        return url
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not any(k.lower().startswith(p) for p in _TRACKING_PREFIXES)
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))


def strip_tracking_params(text: str) -> str:
    """Bỏ utm_*/fbclid/... trong mọi URL, giữ nguyên phần còn lại của văn bản."""
    spans = find_urls(text)
    if not spans:
        return text
    pieces: list[str] = []
    cursor = 0
    for start, end in spans:
        pieces.append(text[cursor:start])
        pieces.append(_strip_tracking(text[start:end]))
        cursor = end
    pieces.append(text[cursor:])
    return "".join(pieces)


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def signature(text: str) -> str:
    """Dạng so sánh nội dung: gộp mọi khoảng trắng, dùng để kiểm tra mất chữ."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()
