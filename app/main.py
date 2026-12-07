"""FastAPI app factory."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import __version__
from app.config import settings
from app.db import init_db
from app.logging_setup import setup_logging
from app.security import NotAuthenticated
from app.web import api, pages
from app.web.deps import STATIC_DIR

log = logging.getLogger("app")


def _start_inline_worker() -> None:
    from app.worker import main as worker_main

    thread = threading.Thread(target=worker_main, name="inline-worker", daemon=True)
    thread.start()
    log.warning("WORKER_INLINE=true — worker chạy trong tiến trình web (chỉ dùng khi dev)")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    setup_logging()
    problems = settings.validate()
    if problems:
        message = "; ".join(problems)
        if settings.is_production:
            raise RuntimeError(f"Cấu hình chưa đủ: {message}")
        log.warning("Cấu hình thiếu (dev vẫn chạy được phần split): %s", message)
    init_db()
    log.info("FB→X Thread Publisher %s khởi động (env=%s)", __version__, settings.env)
    if settings.worker_inline:
        _start_inline_worker()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Facebook to X Thread Publisher",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key or "dev-only-insecure-key",
        session_cookie="fbx_session",
        max_age=60 * 60 * 24 * 14,
        same_site="lax",
        https_only=settings.is_production,
    )

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    app.include_router(pages.router)
    app.include_router(api.router)

    @app.exception_handler(NotAuthenticated)
    async def _not_authenticated(request: Request, _exc: NotAuthenticated):
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "Chưa đăng nhập"}, status_code=401)
        return RedirectResponse("/login", status_code=303)

    return app


app = create_app()
