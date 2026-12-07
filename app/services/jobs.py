"""Tạo và quản lý job publish."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_settings_row
from app.models import ActivityLog, PublishingJob, SourcePost, ThreadPost
from app.sources.facebook_url import parse_facebook_url
from app.splitter.counter import count_urls
from app.splitter.normalizer import content_hash
from app.splitter.service import SplitError, build_plan

ACTIVE_STATUSES = ("PENDING", "PUBLISHING")
FINISHED_STATUSES = ("COMPLETED", "PARTIAL", "FAILED", "CANCELLED", "UNKNOWN")

#: Cách nội dung được đưa vào job: "manual" là dán tay, còn lại là lấy tự động.
FETCH_METHODS = (
    "manual",
    "facebook_noscript",
    "facebook_embed",
    "facebook_mbasic",
    "facebook_www",
)


class JobError(RuntimeError):
    """Job không tạo được hoặc không thao tác được."""


class DuplicateJob(JobError):
    def __init__(self, existing_job_id: str, message: str) -> None:
        super().__init__(message)
        self.existing_job_id = existing_job_id


@dataclass
class JobInput:
    content: str
    source_url: str | None = None
    fetch_method: str = "manual"
    numbering: bool | None = None
    max_characters: int | None = None
    link_policy: str | None = None
    ai_enabled: bool = False
    force: bool = False


def fingerprint_for(canonical_url: str | None, normalized_content: str) -> str:
    basis = (canonical_url or "") + content_hash(normalized_content)
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()


def log_activity(
    session: Session, *, job_id: str | None, event: str, message: str, level: str = "info"
) -> None:
    session.add(
        ActivityLog(job_id=job_id, event=event, message=message[:2000], level=level)
    )


def create_job(session: Session, data: JobInput) -> tuple[PublishingJob, list[str]]:
    config = get_settings_row(session)
    numbering = config.numbering_enabled if data.numbering is None else data.numbering
    max_characters = data.max_characters or config.max_characters
    link_policy = data.link_policy or config.link_policy or "keep"

    warnings: list[str] = []
    canonical_url: str | None = None
    source_post_id: str | None = None

    fetch_method = (data.fetch_method or "manual").strip().lower()
    if fetch_method not in FETCH_METHODS:
        raise JobError(f"Cách lấy nội dung không hợp lệ: {fetch_method}")
    is_manual = fetch_method == "manual"

    if data.source_url:
        try:
            ref = parse_facebook_url(data.source_url)
        except ValueError as exc:
            raise JobError(f"URL không hợp lệ: {exc}") from exc
        canonical_url = ref.canonical_url
        source_post_id = ref.post_id
        if ref.note:
            warnings.append(ref.note)

    try:
        plan = build_plan(
            data.content,
            max_weight=max_characters,
            numbering=numbering,
            link_policy=link_policy,
            cost_warn_usd=config.cost_warn_usd,
        )
    except (SplitError, ValueError) as exc:
        raise JobError(str(exc)) from exc

    warnings.extend(plan.warnings)
    fingerprint = fingerprint_for(canonical_url, plan.normalized)

    if not data.force:
        existing = session.scalars(
            select(PublishingJob)
            .where(
                PublishingJob.fingerprint == fingerprint,
                PublishingJob.status.in_(
                    ("COMPLETED", "PARTIAL", "PENDING", "PUBLISHING", "UNKNOWN")
                ),
            )
            .order_by(PublishingJob.created_at.desc())
            .limit(1)
        ).first()
        if existing is not None:
            raise DuplicateJob(
                existing.id,
                "Nội dung này đã được tạo job trước đó. "
                "Bật 'Đăng lại' nếu thật sự muốn đăng lần nữa.",
            )

    source = SourcePost(
        source_url=data.source_url,
        canonical_url=canonical_url,
        source_post_id=source_post_id,
        original_content=data.content,
        content_hash=content_hash(plan.normalized),
        fetch_method=fetch_method,
        fetch_status="success",
        is_manual=is_manual,
        fetch_warnings="; ".join(warnings) or None,
    )
    session.add(source)
    session.flush()

    job = PublishingJob(
        source_post_id=source.id,
        processed_content=plan.normalized,
        ai_enabled=data.ai_enabled,
        status="PENDING",
        stage="publish",
        total_posts=plan.total_posts,
        published_posts=0,
        numbering=numbering,
        max_characters=max_characters,
        fingerprint=fingerprint,
        estimated_cost_usd=float(plan.estimated_cost_usd),
    )
    session.add(job)
    session.flush()

    for index, (text, weight) in enumerate(
        zip(plan.posts, plan.weights, strict=True), start=1
    ):
        session.add(
            ThreadPost(
                job_id=job.id,
                sequence=index,
                content=text,
                weighted_length=weight,
                status="PENDING",
                has_url=count_urls(text) > 0,
                text_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        )

    log_activity(
        session,
        job_id=job.id,
        event="job_created",
        message=f"{plan.total_posts} post, ước tính ${float(plan.estimated_cost_usd):.3f}"
        + (f", nguồn {canonical_url}" if canonical_url else ", nguồn dán tay"),
    )
    session.commit()
    return job, warnings


def get_job(session: Session, job_id: str) -> PublishingJob | None:
    return session.scalars(
        select(PublishingJob)
        .where(PublishingJob.id == job_id)
        .options(selectinload(PublishingJob.posts), selectinload(PublishingJob.source))
    ).first()


def list_jobs(session: Session, limit: int = 50, offset: int = 0) -> Sequence[PublishingJob]:
    return session.scalars(
        select(PublishingJob)
        .options(selectinload(PublishingJob.source))
        .order_by(PublishingJob.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()


def count_jobs(session: Session) -> int:
    from sqlalchemy import func

    return int(session.scalar(select(func.count(PublishingJob.id))) or 0)


def reset_for_retry(session: Session, job_id: str) -> PublishingJob:
    job = get_job(session, job_id)
    if job is None:
        raise JobError("Không tìm thấy job")
    if job.status == "COMPLETED":
        raise JobError("Job đã hoàn tất, không cần chạy lại")
    if job.status == "CANCELLED":
        raise JobError("Job đã bị huỷ")
    for post in job.posts:
        if post.status == "PUBLISHING":
            post.status = "UNKNOWN"
        elif post.status == "FAILED":
            post.status = "PENDING"
        # UNKNOWN giữ nguyên để worker đối soát trước khi đăng
    job.status = "PENDING"
    job.error_message = None
    job.lease_owner = None
    job.lease_expires_at = None
    log_activity(session, job_id=job.id, event="job_retry", message="Người dùng yêu cầu chạy lại")
    session.commit()
    return job


def cancel_job(session: Session, job_id: str) -> PublishingJob:
    job = get_job(session, job_id)
    if job is None:
        raise JobError("Không tìm thấy job")
    if job.status not in ACTIVE_STATUSES:
        raise JobError(f"Không thể huỷ job ở trạng thái {job.status}")
    if job.published_posts:
        raise JobError("Đã có post được đăng — không thể huỷ, chỉ có thể tiếp tục")
    job.status = "CANCELLED"
    log_activity(session, job_id=job.id, event="job_cancelled", message="Huỷ trước khi đăng")
    session.commit()
    return job


def progress_of(job: PublishingJob) -> dict:
    done = sum(1 for post in job.posts if post.status == "PUBLISHED")
    return {
        "published": done,
        "total": job.total_posts,
        "percent": round(done * 100 / job.total_posts) if job.total_posts else 0,
    }
