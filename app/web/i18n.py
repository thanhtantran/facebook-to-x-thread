"""Ngôn ngữ và giao diện ở tầng web: đọc/ghi cookie, hàm dịch cho template.

Ngôn ngữ do server quyết định (cookie ``lang``) nên mọi trang đều nhất quán, không
bị nhấp nháy như khi dịch bằng JavaScript. Giao diện thì ngược lại: JS đổi ngay
``data-theme`` trên ``<html>`` và ghi lại cookie để lần tải sau server dựng đúng
ngay từ đầu.
"""

from __future__ import annotations

from collections.abc import Callable

from starlette.requests import Request

from app import i18n

COOKIE_LANG = "lang"
COOKIE_THEME = "theme"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365

THEMES = ("light", "dark")
DEFAULT_THEME = "light"


def _preferred_from_header(header: str | None) -> str | None:
    """Lấy ngôn ngữ ưu tiên đầu tiên trong ``Accept-Language``."""

    if not header:
        return None
    for chunk in header.split(","):
        tag = chunk.split(";")[0].strip()
        if tag:
            code = i18n.normalise_lang(tag)
            if code in i18n.LANGS:
                return code
    return None


def lang_of(request: Request) -> str:
    """Cookie trước, rồi ``Accept-Language``, cuối cùng là tiếng Việt."""

    cookie = request.cookies.get(COOKIE_LANG)
    if cookie:
        return i18n.normalise_lang(cookie)
    return _preferred_from_header(request.headers.get("accept-language")) or i18n.DEFAULT_LANG


def theme_of(request: Request) -> str:
    value = (request.cookies.get(COOKIE_THEME) or "").strip().lower()
    return value if value in THEMES else DEFAULT_THEME


def other_lang(lang: str) -> str:
    return "en" if lang == "vi" else "vi"


def translator(lang: str) -> Callable[..., str]:
    """Trả ``tr(key, **params)`` đã gắn ngôn ngữ — dùng trong template."""

    def tr(key: str, **params: object) -> str:
        return i18n.translate(lang, key, **params)

    return tr


def safe_next(value: str | None, fallback: str = "/") -> str:
    """Chỉ cho phép đường dẫn nội bộ, tránh open redirect qua ``next``."""

    if not value:
        return fallback
    candidate = value.strip()
    if not candidate.startswith("/") or candidate.startswith("//"):
        return fallback
    if "\\" in candidate or "\r" in candidate or "\n" in candidate:
        return fallback
    return candidate
