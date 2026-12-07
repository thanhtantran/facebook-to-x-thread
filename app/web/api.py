"""JSON API + SSE."""

from __future__ import annotations

import json
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text

from app import __version__, i18n
from app.config import REASONING_EFFORTS, settings
from app.db import SessionLocal, get_settings_row, session_scope
from app.models import PublishingJob
from app.security import require_user, verify_csrf
from app.services import jobs as job_service
from app.services import llm as llm_service
from app.services.accounts import connection_status, get_account
from app.services.jobs import DuplicateJob, JobError, JobInput
from app.sources.facebook_fetch import SourceFetchError, fetch_facebook_post
from app.splitter.service import SplitError, build_plan
from app.web.i18n import lang_of
from app.worker import worker_alive

router = APIRouter(prefix="/api")

TERMINAL = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}


def csrf_guard(
    request: Request,
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> None:
    if not verify_csrf(request, x_csrf_token):
        raise HTTPException(status_code=403, detail="CSRF token không hợp lệ")


class PreviewRequest(BaseModel):
    content: str = Field(min_length=1)
    max_characters: int | None = None
    numbering: bool | None = None
    link_policy: str | None = None


class JobCreateRequest(PreviewRequest):
    source_url: str | None = None
    fetch_method: str | None = None
    ai_enabled: bool = False
    force: bool = False
    publish_now: bool = True


class SourceFetchRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class AIRefineRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    max_characters: int | None = None
    #: ``thread`` (nhiều post) hoặc ``single`` (một post ngắn).
    mode: str = "thread"


class AITestRequest(BaseModel):
    url: str = ""
    api: str = ""
    model: str = ""
    max_tokens: int | None = None
    reasoning_effort: str = ""


class SettingsUpdate(BaseModel):
    numbering_enabled: bool | None = None
    max_characters: int | None = None
    auto_publish: bool | None = None
    retry_limit: int | None = None
    link_policy: str | None = None
    cost_warn_usd: float | None = None
    ai_enabled: bool | None = None
    llm_url: str | None = None
    llm_model: str | None = None
    llm_max_tokens: int | None = None
    llm_reasoning_effort: str | None = None


@router.get("/health")
def health() -> dict:
    db_ok = True
    try:
        with SessionLocal() as session:
            session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "version": __version__,
        "database": db_ok,
        "worker_alive": worker_alive(),
    }


@router.post("/preview", dependencies=[Depends(require_user), Depends(csrf_guard)])
def preview(request: Request, payload: PreviewRequest) -> dict:
    with SessionLocal() as session:
        config = get_settings_row(session)
        try:
            plan = build_plan(
                payload.content,
                max_weight=payload.max_characters or config.max_characters,
                numbering=(
                    config.numbering_enabled if payload.numbering is None else payload.numbering
                ),
                link_policy=payload.link_policy or config.link_policy or "keep",
                cost_warn_usd=config.cost_warn_usd,
                lang=lang_of(request),
            )
        except SplitError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    data = plan.as_dict()
    data["backend"] = settings.x_backend
    data["cost_applicable"] = settings.x_backend == "api"
    for post in data["posts"]:
        post["over"] = post["weight"] > (payload.max_characters or config.max_characters)
    return data


@router.post("/sources/facebook", dependencies=[Depends(require_user), Depends(csrf_guard)])
def fetch_source(payload: SourceFetchRequest) -> dict:
    """Đọc nội dung bài Facebook công khai từ link người dùng dán."""

    try:
        post = fetch_facebook_post(payload.url)
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail=f"Link Facebook không hợp lệ: {exc}"
        ) from exc
    except SourceFetchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "content": post.text,
        "canonical_url": post.canonical_url,
        "method": post.method,
        "warnings": list(post.warnings),
    }


@router.post("/ai/refine", dependencies=[Depends(require_user), Depends(csrf_guard)])
def ai_refine(request: Request, payload: AIRefineRequest) -> dict:
    """Viết lại bài đã dán thành nội dung hợp với X, giữ nguyên dữ kiện."""

    lang = lang_of(request)

    def fail(exc: llm_service.LLMError) -> HTTPException:
        return HTTPException(
            status_code=422, detail=i18n.translate(lang, exc.key, **exc.params)
        )

    with SessionLocal() as session:
        row = get_settings_row(session)
        limit = payload.max_characters or row.max_characters
        try:
            config = llm_service.load_config(session)
            result = llm_service.refine(
                payload.content,
                config,
                max_characters=limit,
                language=lang,
                mode=payload.mode,
            )
        except llm_service.LLMError as exc:
            raise fail(exc) from exc

    warnings = [i18n.translate(lang, "ai.warn.rewritten")]
    if result.steps > 1:
        warnings.append(i18n.translate(lang, "ai.warn.condensed", n=result.steps))
    if payload.mode == "single" and len(result.content) > limit:
        warnings.append(
            i18n.translate(
                lang, "ai.warn.single_over", n=len(result.content), limit=limit
            )
        )
    return {
        "content": result.content,
        "model": result.model,
        "latency_ms": result.latency_ms,
        "steps": result.steps,
        "warnings": warnings,
    }


@router.post("/ai/test", dependencies=[Depends(require_user), Depends(csrf_guard)])
def ai_test(request: Request, payload: AITestRequest) -> dict:
    """Kiểm tra URL/khoá/model ngay trên form Cài đặt, trước khi lưu."""

    lang = lang_of(request)
    with SessionLocal() as session:
        row = get_settings_row(session)
        try:
            api_key = payload.api.strip() or (llm_service.decrypt_key(row) or "")
        except llm_service.LLMError as exc:
            raise HTTPException(
                status_code=422, detail=i18n.translate(lang, exc.key, **exc.params)
            ) from exc
        effort = payload.reasoning_effort.strip().lower()
        if effort and effort not in REASONING_EFFORTS:
            raise HTTPException(
                status_code=422,
                detail=i18n.translate(lang, "ai.err.reasoning"),
            )
        config = llm_service.LLMConfig(
            url=payload.url.strip() or (row.llm_url or "") or settings.llm_url,
            model=payload.model.strip() or (row.llm_model or "") or settings.llm_model,
            api_key=api_key or settings.llm_api,
            max_tokens=(
                payload.max_tokens
                or row.llm_max_tokens
                or settings.llm_max_tokens
            ),
            reasoning_effort=(
                effort
                or row.llm_reasoning_effort
                or settings.llm_reasoning_effort
            ),
        )
        if not config.ready:
            raise HTTPException(
                status_code=422,
                detail=i18n.translate(lang, "ai.err.incomplete"),
            )
        try:
            result = llm_service.check(config)
        except llm_service.LLMError as exc:
            raise HTTPException(
                status_code=422, detail=i18n.translate(lang, exc.key, **exc.params)
            ) from exc

    return {"ok": True, "model": result.model, "latency_ms": result.latency_ms}


@router.post("/jobs", dependencies=[Depends(require_user), Depends(csrf_guard)])
def create_job(payload: JobCreateRequest) -> JSONResponse:
    with session_scope() as session:
        try:
            job, warnings = job_service.create_job(
                session,
                JobInput(
                    content=payload.content,
                    source_url=payload.source_url or None,
                    fetch_method=payload.fetch_method or "manual",
                    numbering=payload.numbering,
                    max_characters=payload.max_characters,
                    link_policy=payload.link_policy,
                    ai_enabled=payload.ai_enabled,
                    force=payload.force,
                ),
            )
        except DuplicateJob as exc:
            return JSONResponse(
                status_code=409,
                content={
                    "detail": str(exc),
                    "existing_job_id": exc.existing_job_id,
                },
            )
        except JobError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        if not payload.publish_now:
            job.stage = "hold"
        session.commit()
        return JSONResponse(
            status_code=201,
            content={
                "job_id": job.id,
                "status": job.status,
                "total_posts": job.total_posts,
                "estimated_cost_usd": job.estimated_cost_usd,
                "warnings": warnings,
                "url": f"/jobs/{job.id}",
            },
        )


def _job_payload(job: PublishingJob) -> dict:
    return {
        "job_id": job.id,
        "status": job.status,
        "stage": job.stage,
        "published": sum(1 for p in job.posts if p.status == "PUBLISHED"),
        "total": job.total_posts,
        "error": job.error_message,
        "posts": [
            {
                "index": p.sequence,
                "status": p.status,
                "x_post_id": p.x_post_id,
                "weight": p.weighted_length,
                "preview": p.content[:80],
            }
            for p in sorted(job.posts, key=lambda item: item.sequence)
        ],
    }


@router.get("/jobs/{job_id}", dependencies=[Depends(require_user)])
def job_status(job_id: str) -> dict:
    with SessionLocal() as session:
        job = job_service.get_job(session, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy job")
        return _job_payload(job)


@router.get("/jobs/{job_id}/events", dependencies=[Depends(require_user)])
def job_events(job_id: str) -> StreamingResponse:
    def stream():
        last: str | None = None
        for _ in range(900):
            with SessionLocal() as session:
                job = job_service.get_job(session, job_id)
                if job is None:
                    yield "event: error\ndata: {\"detail\":\"not_found\"}\n\n"
                    return
                payload = _job_payload(job)
            encoded = json.dumps(payload, ensure_ascii=False)
            if encoded != last:
                yield f"event: progress\ndata: {encoded}\n\n"
                last = encoded
            if payload["status"] in TERMINAL:
                yield "event: done\ndata: {}\n\n"
                return
            time.sleep(1.0)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/jobs/{job_id}/retry", dependencies=[Depends(require_user), Depends(csrf_guard)])
def retry_job(job_id: str) -> dict:
    with session_scope() as session:
        try:
            job = job_service.reset_for_retry(session, job_id)
        except JobError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"job_id": job.id, "status": job.status}


@router.post("/jobs/{job_id}/cancel", dependencies=[Depends(require_user), Depends(csrf_guard)])
def cancel_job(job_id: str) -> dict:
    with session_scope() as session:
        try:
            job = job_service.cancel_job(session, job_id)
        except JobError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return {"job_id": job.id, "status": job.status}


@router.get("/settings", dependencies=[Depends(require_user)])
def read_settings() -> dict:
    with SessionLocal() as session:
        config = get_settings_row(session)
        return {
            "numbering_enabled": config.numbering_enabled,
            "max_characters": config.max_characters,
            "auto_publish": config.auto_publish,
            "retry_limit": config.retry_limit,
            "link_policy": config.link_policy,
            "cost_warn_usd": config.cost_warn_usd,
            "ai_enabled": config.ai_enabled,
            "llm_url": config.llm_url,
            "llm_model": config.llm_model,
            "llm_max_tokens": config.llm_max_tokens or settings.llm_max_tokens,
            "llm_reasoning_effort": (
                config.llm_reasoning_effort or settings.llm_reasoning_effort
            ),
            "llm_api_set": bool(config.llm_api or settings.llm_api),
        }


@router.put("/settings", dependencies=[Depends(require_user), Depends(csrf_guard)])
def update_settings(payload: SettingsUpdate) -> dict:
    values = payload.model_dump(exclude_none=True)
    effort = values.get("llm_reasoning_effort")
    if effort is not None and effort not in REASONING_EFFORTS:
        raise HTTPException(
            status_code=422,
            detail=f"llm_reasoning_effort must be one of {', '.join(REASONING_EFFORTS)}",
        )
    tokens = values.get("llm_max_tokens")
    if tokens is not None and not 16 <= tokens <= 8192:
        raise HTTPException(status_code=422, detail="llm_max_tokens must be 16–8192")
    with session_scope() as session:
        config = get_settings_row(session)
        for field_name, value in values.items():
            setattr(config, field_name, value)
        session.commit()
    return read_settings()


@router.get("/x/account", dependencies=[Depends(require_user)])
def x_account() -> dict:
    with SessionLocal() as session:
        if settings.x_backend != "api":
            return connection_status(session)
        account = get_account(session)
        if account is None:
            return {"connected": False}
        return {
            "connected": True,
            "username": account.username,
            "account_id": account.account_id,
            "scopes": account.token_scopes,
            "expires_at": (
                account.token_expires_at.isoformat() if account.token_expires_at else None
            ),
        }
