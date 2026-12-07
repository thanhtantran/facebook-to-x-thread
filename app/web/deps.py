"""Tiện ích dùng chung cho tầng web."""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import __version__, i18n
from app.config import settings
from app.security import csrf_token
from app.web.i18n import lang_of, other_lang, theme_of, translator

WEB_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def render(request: Request, name: str, **context) -> object:
    lang = lang_of(request)
    payload = {
        "request": request,
        "csrf_token": csrf_token(request),
        "user": request.session.get("user"),
        "version": __version__,
        "base_url": settings.base_url,
        "lang": lang,
        "theme": theme_of(request),
        "tr": translator(lang),
        "other_lang": other_lang(lang),
        "i18n_messages": i18n.messages(lang),
    }
    payload.update(context)
    return templates.TemplateResponse(request, name, payload)
