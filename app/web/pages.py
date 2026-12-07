"""Các trang HTML (server-rendered)."""

from __future__ import annotations

import logging
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

from app import i18n
from app.config import REASONING_EFFORTS
from app.config import settings as app_settings
from app.crypto import get_cipher
from app.db import SessionLocal, get_settings_row, session_scope
from app.security import (
    NotAuthenticated,
    current_user,
    login_allowed,
    record_login_attempt,
    sign_in,
    sign_out,
    verify_csrf,
    verify_password,
)
from app.services import jobs as job_service
from app.services import llm as llm_service
from app.services.accounts import connection_status, disconnect, get_account, save_tokens
from app.services.jobs import DuplicateJob, JobError, JobInput
from app.web.deps import render
from app.web.i18n import COOKIE_LANG, COOKIE_MAX_AGE, COOKIE_THEME, lang_of, safe_next
from app.x.client import XClient, XError
from app.x.oauth import (
    SCOPES,
    build_authorize_url,
    exchange_code,
    generate_pkce,
)

log = logging.getLogger(__name__)
router = APIRouter()


def _redirect(path: str) -> RedirectResponse:
    return RedirectResponse(path, status_code=303)


def _msg(text: str) -> str:
    return f"?msg={quote(text)}"


def _err(text: str) -> str:
    return f"?error={quote(text)}"


def _t(request: Request, key: str, **params: object) -> str:
    """Dịch một khoá theo ngôn ngữ đang chọn của người dùng."""

    return i18n.translate(lang_of(request), key, **params)


def _apply_lang(request: Request, response: RedirectResponse, code: str) -> RedirectResponse:
    response.set_cookie(
        COOKIE_LANG,
        i18n.normalise_lang(code),
        max_age=COOKIE_MAX_AGE,
        samesite="lax",
        path="/",
    )
    return response


def _require_form_csrf(request: Request, token: str | None) -> None:
    if not verify_csrf(request, token):
        raise HTTPException(status_code=403, detail="CSRF token không hợp lệ")


# --------------------------------------------------------------------- auth
@router.get("/login")
def login_page(request: Request):
    if current_user(request):
        return _redirect("/")
    return render(request, "login.html", error=None)


@router.post("/login")
def login_submit(request: Request, password: str = Form(""), username: str = Form("")):
    if not login_allowed(request):
        return render(request, "login.html", error=_t(request, "login.error.too_many"))
    record_login_attempt(request)
    if username.strip() != app_settings.admin_username or not verify_password(
        password, app_settings.admin_password_hash
    ):
        return render(request, "login.html", error=_t(request, "login.error.bad_credentials"))
    sign_in(request, username.strip())
    return _redirect("/")


# ------------------------------------------------------------ ngôn ngữ / giao diện
@router.get("/lang/{code}")
def switch_lang(request: Request, code: str, next_url: str = Query("/", alias="next")):
    """Đổi ngôn ngữ bằng cookie rồi quay lại đúng trang đang xem."""

    return _apply_lang(request, _redirect(safe_next(next_url)), code)


@router.get("/theme/{mode}")
def switch_theme(request: Request, mode: str, next_url: str = Query("/", alias="next")):
    """Đường dự phòng khi không có JavaScript; bình thường nút đổi ngay tại chỗ."""

    response = _redirect(safe_next(next_url))
    response.set_cookie(
        COOKIE_THEME,
        "dark" if mode.strip().lower() == "dark" else "light",
        max_age=COOKIE_MAX_AGE,
        samesite="lax",
        path="/",
    )
    return response


@router.post("/logout")
def logout(request: Request, csrf: str = Form("")):
    _require_form_csrf(request, csrf)
    sign_out(request)
    return _redirect("/login")


# ------------------------------------------------------------------- compose
@router.get("/")
def compose_page(request: Request):
    if not current_user(request):
        raise NotAuthenticated()
    with SessionLocal() as session:
        config = get_settings_row(session)
        status = connection_status(session)
        config_snapshot = {
            "numbering_enabled": config.numbering_enabled,
            "max_characters": config.max_characters,
            "auto_publish": config.auto_publish,
            "link_policy": config.link_policy,
            "cost_warn_usd": config.cost_warn_usd,
        }
        # Sẵn sàng khi bật AI và có đủ URL + model, dù giá trị đến từ Cài đặt hay .env.
        ai_ready = bool(
            config.ai_enabled
            and ((config.llm_url or "").strip() or app_settings.llm_url)
            and ((config.llm_model or "").strip() or app_settings.llm_model)
        )
    return render(
        request,
        "compose.html",
        config=config_snapshot,
        ai_ready=ai_ready,
        connected=status["connected"],
        username=status["username"],
        msg=request.query_params.get("msg"),
        error=request.query_params.get("error"),
    )


@router.post("/compose")
def compose_submit(
    request: Request,
    content: str = Form(""),
    source_url: str = Form(""),
    fetch_method: str = Form("manual"),
    ai_used: str = Form("0"),
    csrf: str = Form(""),
    numbering: str | None = Form(None),
    max_characters: str | None = Form(None),
    link_policy: str = Form("keep"),
    force: str | None = Form(None),
    publish_now: str | None = Form(None),
):
    _require_form_csrf(request, csrf)
    if not current_user(request):
        raise NotAuthenticated()
    with session_scope() as session:
        try:
            job, _warnings = job_service.create_job(
                session,
                JobInput(
                    content=content,
                    source_url=source_url.strip() or None,
                    fetch_method=fetch_method,
                    numbering=bool(numbering),
                    max_characters=int(max_characters) if max_characters else None,
                    link_policy=link_policy,
                    ai_enabled=ai_used == "1",
                    force=bool(force),
                ),
            )
        except DuplicateJob as exc:
            return _redirect(f"/jobs/{exc.existing_job_id}" + _msg(str(exc)))
        except JobError as exc:
            return _redirect("/" + _err(str(exc)))
        if not publish_now:
            job.stage = "hold"
        session.commit()
        job_id = job.id
    return _redirect(f"/jobs/{job_id}")


# ---------------------------------------------------------------------- jobs
@router.get("/jobs")
def jobs_page(request: Request):
    if not current_user(request):
        raise NotAuthenticated()
    with SessionLocal() as session:
        items = job_service.list_jobs(session, limit=50)
        rows = [
            {
                "id": job.id,
                "status": job.status,
                "stage": job.stage,
                "total": job.total_posts,
                "published": job.published_posts,
                "cost": job.estimated_cost_usd,
                "created_at": job.created_at,
                "source_url": job.source.canonical_url if job.source else None,
                "preview": (job.processed_content or "")[:140],
            }
            for job in items
        ]
    return render(request, "jobs.html", rows=rows, msg=request.query_params.get("msg"))


@router.get("/jobs/{job_id}")
def job_detail(request: Request, job_id: str):
    if not current_user(request):
        raise NotAuthenticated()
    with SessionLocal() as session:
        job = job_service.get_job(session, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        posts = [
            {
                "index": post.sequence,
                "content": post.content,
                "weight": post.weighted_length,
                "status": post.status,
                "x_post_id": post.x_post_id,
                "error": post.error_message,
                "retry_count": post.retry_count,
            }
            for post in sorted(job.posts, key=lambda item: item.sequence)
        ]
        status = connection_status(session)
        payload = {
            "id": job.id,
            "status": job.status,
            "stage": job.stage,
            "total": job.total_posts,
            "published": job.published_posts,
            "estimated_cost": job.estimated_cost_usd,
            "actual_cost": job.actual_cost_usd,
            "error": job.error_message,
            "created_at": job.created_at,
            "max_characters": job.max_characters,
            "numbering": job.numbering,
            "source_url": job.source.source_url if job.source else None,
            "canonical_url": job.source.canonical_url if job.source else None,
            "is_manual": job.source.is_manual if job.source else True,
        }
    return render(
        request,
        "job_detail.html",
        job=payload,
        posts=posts,
        connected=status["connected"],
        msg=request.query_params.get("msg"),
        error=request.query_params.get("error"),
    )


@router.post("/jobs/{job_id}/retry")
def job_retry(request: Request, job_id: str, csrf: str = Form("")):
    _require_form_csrf(request, csrf)
    if not current_user(request):
        raise NotAuthenticated()
    with session_scope() as session:
        try:
            job_service.reset_for_retry(session, job_id)
        except JobError as exc:
            return _redirect(f"/jobs/{job_id}" + _err(str(exc)))
    return _redirect(f"/jobs/{job_id}" + _msg(_t(request, "jobs.retry_queued")))


@router.post("/jobs/{job_id}/publish")
def job_publish(request: Request, job_id: str, csrf: str = Form("")):
    _require_form_csrf(request, csrf)
    if not current_user(request):
        raise NotAuthenticated()
    with session_scope() as session:
        job = job_service.get_job(session, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        if job.status != "PENDING":
            return _redirect(
                f"/jobs/{job_id}" + _err(_t(request, "jobs.state", status=job.status))
            )
        job.stage = "publish"
        session.commit()
    return _redirect(f"/jobs/{job_id}" + _msg(_t(request, "jobs.publish_soon")))


@router.post("/jobs/{job_id}/cancel")
def job_cancel(request: Request, job_id: str, csrf: str = Form("")):
    _require_form_csrf(request, csrf)
    if not current_user(request):
        raise NotAuthenticated()
    with session_scope() as session:
        try:
            job_service.cancel_job(session, job_id)
        except JobError as exc:
            return _redirect(f"/jobs/{job_id}" + _err(str(exc)))
    return _redirect(f"/jobs/{job_id}" + _msg(_t(request, "jobs.cancelled")))


# ------------------------------------------------------------------ settings
@router.get("/settings")
def settings_page(request: Request):
    if not current_user(request):
        raise NotAuthenticated()
    with SessionLocal() as session:
        config = get_settings_row(session)
        snapshot = {
            "numbering_enabled": config.numbering_enabled,
            "max_characters": config.max_characters,
            "auto_publish": config.auto_publish,
            "retry_limit": config.retry_limit,
            "link_policy": config.link_policy,
            "cost_warn_usd": config.cost_warn_usd,
            "ai_enabled": config.ai_enabled,
            "llm_url": config.llm_url,
            "llm_model": config.llm_model,
            "llm_max_tokens": config.llm_max_tokens or app_settings.llm_max_tokens,
            "llm_reasoning_effort": (
                config.llm_reasoning_effort or app_settings.llm_reasoning_effort
            ),
            #: Phân biệt “người dùng đã chọn” với “đang lấy nền từ .env”.
            "llm_max_tokens_set": config.llm_max_tokens is not None,
            "llm_reasoning_effort_set": config.llm_reasoning_effort is not None,
            "has_key": bool(config.llm_api or app_settings.llm_api),
            "key_last4": llm_service.key_last4(config),
        }
    return render(
        request,
        "settings.html",
        config=snapshot,
        efforts=REASONING_EFFORTS,
        defaults={
            "max_tokens": app_settings.llm_max_tokens,
            "reasoning_effort": app_settings.llm_reasoning_effort,
        },
        msg=request.query_params.get("msg"),
        error=request.query_params.get("error"),
    )


@router.post("/settings")
def settings_submit(
    request: Request,
    csrf: str = Form(""),
    numbering_enabled: str | None = Form(None),
    max_characters: int = Form(280),
    auto_publish: str | None = Form(None),
    retry_limit: int = Form(5),
    link_policy: str = Form("keep"),
    cost_warn_usd: float = Form(0.5),
    ai_enabled: str | None = Form(None),
    llm_url: str = Form(""),
    llm_api: str = Form(""),
    llm_model: str = Form(""),
    llm_max_tokens: str = Form(""),
    llm_reasoning_effort: str = Form(""),
    llm_api_clear: str | None = Form(None),
):
    _require_form_csrf(request, csrf)
    if not current_user(request):
        raise NotAuthenticated()
    if not 50 <= max_characters <= 25000:
        return _redirect("/settings" + _err(_t(request, "settings.err.maxchars")))

    url = llm_url.strip()
    model = llm_model.strip()
    api = llm_api.strip()
    if url and not url.lower().startswith(("http://", "https://")):
        return _redirect("/settings" + _err(_t(request, "ai.err.url")))
    if ai_enabled and (not url or not model):
        return _redirect("/settings" + _err(_t(request, "ai.err.incomplete")))

    tokens: int | None = None
    if llm_max_tokens.strip():
        try:
            tokens = int(llm_max_tokens.strip())
        except ValueError:
            return _redirect("/settings" + _err(_t(request, "ai.err.max_tokens")))
        if not 16 <= tokens <= 8192:
            return _redirect("/settings" + _err(_t(request, "ai.err.max_tokens")))

    effort: str | None = None
    if llm_reasoning_effort.strip():
        effort = llm_reasoning_effort.strip().lower()
        if effort not in REASONING_EFFORTS:
            return _redirect("/settings" + _err(_t(request, "ai.err.reasoning")))

    with session_scope() as session:
        config = get_settings_row(session)
        config.numbering_enabled = bool(numbering_enabled)
        config.max_characters = max_characters
        config.auto_publish = bool(auto_publish)
        config.retry_limit = max(1, retry_limit)
        config.link_policy = link_policy
        config.cost_warn_usd = max(0.0, cost_warn_usd)
        config.ai_enabled = bool(ai_enabled)
        config.llm_url = url or None
        config.llm_model = model or None
        config.llm_max_tokens = tokens
        config.llm_reasoning_effort = effort
        if llm_api_clear:
            config.llm_api = None
        elif api:
            try:
                config.llm_api = get_cipher().encrypt(api)
            except RuntimeError:
                return _redirect("/settings" + _err(_t(request, "ai.err.key")))
        session.commit()
    return _redirect("/settings" + _msg(_t(request, "settings.saved")))


# --------------------------------------------------------------- connections
def connection_status_for_page():
    with SessionLocal() as session:
        return connection_status(session)


@router.get("/connections")
def connections_page(request: Request):
    if not current_user(request):
        raise NotAuthenticated()
    with SessionLocal() as session:
        account = get_account(session)
        payload = (
            {
                "username": account.username,
                "account_id": account.account_id,
                "scopes": account.token_scopes,
                "expires_at": account.token_expires_at,
                "connected_at": account.connected_at,
            }
            if account
            else None
        )
    return render(
        request,
        "connections.html",
        account=payload,
        backend=app_settings.x_backend,
        cli_status=connection_status_for_page(),
        configured=bool(app_settings.x_client_id and app_settings.x_client_secret),
        msg=request.query_params.get("msg"),
        error=request.query_params.get("error"),
    )


@router.get("/x/start")
def x_start(request: Request):
    if not current_user(request):
        raise NotAuthenticated()
    if app_settings.x_backend != "api":
        return _redirect("/connections" + _err(_t(request, "connections.err.oauth_api_only")))
    if not app_settings.x_client_id:
        return _redirect("/connections" + _err(_t(request, "connections.err.client_id")))
    verifier, challenge = generate_pkce()
    state = generate_pkce()[0][:32]
    request.session["oauth_verifier"] = verifier
    request.session["oauth_state"] = state
    url = build_authorize_url(
        app_settings.x_client_id, app_settings.x_redirect_uri, state, challenge
    )
    return RedirectResponse(url, status_code=302)


@router.get("/x/callback")
async def x_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    if app_settings.x_backend != "api":
        return _redirect("/connections" + _err(_t(request, "connections.err.oauth_api_only")))
    if error:
        return _redirect("/connections" + _err(_t(request, "connections.err.denied", error=error)))
    if not current_user(request):
        raise NotAuthenticated()
    expected_state = request.session.pop("oauth_state", None)
    verifier = request.session.pop("oauth_verifier", None)
    if not code or not verifier or state != expected_state:
        return _redirect("/connections" + _err(_t(request, "connections.err.session")))
    try:
        tokens = await exchange_code(
            client_id=app_settings.x_client_id,
            client_secret=app_settings.x_client_secret,
            code=code,
            redirect_uri=app_settings.x_redirect_uri,
            code_verifier=verifier,
        )
        with XClient(tokens.access_token) as client:
            me = client.me()
    except (RuntimeError, XError) as exc:
        log.warning("OAuth callback lỗi: %s", exc)
        return _redirect(
            "/connections" + _err(_t(request, "connections.err.token", detail=str(exc)))
        )

    missing = sorted(set(SCOPES) - set((tokens.scope or "").split()))
    if missing:
        log.warning("Thiếu scope: %s", missing)

    with SessionLocal() as session:
        save_tokens(
            session,
            tokens=tokens,
            account_id=str(me.get("id", "")),
            username=str(me.get("username", "")),
        )
    return _redirect("/connections" + _msg(_t(request, "connections.connected")))


@router.post("/x/disconnect")
def x_disconnect(request: Request, csrf: str = Form("")):
    _require_form_csrf(request, csrf)
    if not current_user(request):
        raise NotAuthenticated()
    if app_settings.x_backend != "api":
        return _redirect("/connections" + _err(_t(request, "connections.err.cli_cookie")))
    with SessionLocal() as session:
        disconnect(session)
    return _redirect("/connections" + _msg(_t(request, "connections.disconnected")))