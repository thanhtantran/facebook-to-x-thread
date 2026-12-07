"""Publish thread lên X, chịu được lỗi giữa chừng mà không tạo bài trùng.

Nguyên tắc bất di bất dịch:
  1. Ghi trạng thái TRƯỚC khi gửi request (persist-before-send).
  2. Timeout không chứng minh được X đã thất bại -> UNKNOWN, đối soát trước khi retry.
  3. Đã đăng thì không bao giờ đăng lại; resume từ post chưa đăng đầu tiên.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.db import session_scope
from app.models import ApiUsage, PublishingJob, ThreadPost, utcnow
from app.pricing import POST_CREATE_USD, POST_CREATE_WITH_URL_USD
from app.x.client import (
    XAmbiguousError,
    XAuthError,
    XError,
    XPermissionError,
    XRateLimitError,
    XRequestError,
    XTransientError,
)

log = logging.getLogger(__name__)

_URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)


class PublishAborted(RuntimeError):
    """Dừng job vì lý do không thể tự phục hồi."""

    def __init__(self, message: str, status: str) -> None:
        super().__init__(message)
        self.status = status


class AmbiguousNeedsReview(PublishAborted):
    """Đã gửi nhưng chưa xác định được kết quả; cần người dùng kiểm tra trên X."""


def text_fingerprint(text: str) -> str:
    """Dấu vân tay nội dung dùng khi đối soát.

    X thay URL bằng t.co nên không so khớp nguyên văn được — bỏ URL, bỏ khoảng
    trắng, lấy 120 ký tự đầu.
    """
    stripped = _URL_RE.sub(" ", text or "")
    compact = re.sub(r"\s+", "", stripped).lower()
    return hashlib.sha256(compact[:120].encode("utf-8")).hexdigest()


@dataclass
class PublisherDeps:
    client: object  # XClient hoặc fake trong test
    user_id: str | None = None
    retry_limit: int = 5
    sleeper: Callable[[float], None] = time.sleep
    clock: Callable[[], datetime] = utcnow
    max_backoff: float = 60.0
    on_event: Callable[[str, str], None] | None = None
    events: list[tuple[str, str]] = field(default_factory=list)

    def emit(self, event: str, message: str) -> None:
        self.events.append((event, message))
        if self.on_event:
            self.on_event(event, message)
        log.info("job event %s: %s", event, message)


class ThreadPublisher:
    def __init__(self, session: Session, job: PublishingJob, deps: PublisherDeps) -> None:
        self.session = session
        self.job = job
        self.deps = deps

    # ------------------------------------------------------------------ helpers
    def _posts(self) -> list[ThreadPost]:
        return sorted(self.job.posts, key=lambda p: p.sequence)

    def _published_count(self) -> int:
        return sum(1 for p in self._posts() if p.status == "PUBLISHED")

    def _finish(self, status: str, message: str | None = None) -> str:
        self.job.status = status
        self.job.published_posts = self._published_count()
        if message:
            self.job.error_message = message
        if status in {"COMPLETED", "FAILED", "CANCELLED"}:
            self.job.completed_at = self.deps.clock()
        self.session.commit()
        self.deps.emit("job_status", f"{status}: {message or ''}".strip())
        return status

    def _record_usage(self, has_url: bool) -> None:
        if getattr(self.deps.client, "backend", "api") == "twitter_cli":
            return  # Not official API usage; no invented CLI pricing.
        cost = POST_CREATE_WITH_URL_USD if has_url else POST_CREATE_USD
        self.job.actual_cost_usd = float(self.job.actual_cost_usd or 0.0) + float(cost)
        self.session.add(
            ApiUsage(
                endpoint="/2/tweets",
                cost_usd=float(cost),
                job_id=self.job.id,
            )
        )

    # ------------------------------------------------------------- reconciliation
    def _reconcile(self, post: ThreadPost) -> str | None:
        """Tìm post đã được tạo trên X nhưng ta không nhận được id."""
        if not self.deps.user_id:
            return None
        try:
            candidates = self.deps.client.list_recent_posts(  # type: ignore[attr-defined]
                self.deps.user_id, since_id=post.parent_x_post_id
            )
        except XError as exc:
            self.deps.emit("reconcile_failed", f"Không đối soát được: {exc}")
            return None
        if not post.attempt_started_at:
            return None
        started = post.attempt_started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        matches = []
        for candidate in candidates:
            try:
                created = datetime.fromisoformat(candidate["created_at"].replace("Z", "+00:00"))
                if created.tzinfo is None:
                    continue
                refs = candidate["referenced_tweets"]
                parents = [str(ref["id"]) for ref in refs if ref["type"] == "replied_to"]
                expected = [post.parent_x_post_id] if post.parent_x_post_id else []
                if parents != expected or str(candidate["author_id"]) != self.deps.user_id:
                    continue
                if not (
                    started - timedelta(seconds=2)
                    <= created
                    <= started + timedelta(seconds=120)
                ):
                    continue
                # Full exact text, not truncated/URL-stripped fingerprints. A false
                # negative (e.g. t.co) is safer than attaching an unrelated post.
                if candidate["text"] != post.content:
                    continue
                ident = str(candidate["id"])
                if re.fullmatch(r"[0-9]+", ident):
                    matches.append(ident)
            except (KeyError, TypeError, ValueError):
                continue
        return matches[0] if len(matches) == 1 else None

    # ------------------------------------------------------------------ publish
    def _publish_one(self, post: ThreadPost, parent_id: str | None) -> str:
        """Đăng một post; trả về x_post_id. Ném PublishAborted khi phải dừng job."""
        if post.status == "PUBLISHING":
            post.status = "UNKNOWN"  # Recovered worker may have sent before dying.
            self.session.commit()
        if post.status == "UNKNOWN":
            found = self._reconcile(post)
            if not found:
                raise AmbiguousNeedsReview(
                    f"Post {post.sequence}: chưa rõ đã đăng hay chưa. "
                    "Mở X kiểm tra rồi bấm 'Tiếp tục' nếu chưa có.",
                    "UNKNOWN",
                )
            post.status = "PUBLISHED"
            post.x_post_id = found
            post.error_message = "Đã đối soát: post tồn tại trên X"
            self.job.published_posts = self._published_count()
            self.session.commit()
            self.deps.emit("reconciled", f"Post {post.sequence} khớp id {found}")
            return found

        attempt = 0
        while attempt < self.deps.retry_limit:
            attempt += 1
            post.retry_count = (post.retry_count or 0) + 1
            post.status = "PUBLISHING"
            post.attempt_started_at = self.deps.clock()
            post.parent_x_post_id = parent_id
            self.session.commit()  # persist-before-send

            try:
                post_id = self.deps.client.create_post(  # type: ignore[attr-defined]
                    post.content, reply_to=parent_id
                )
            except XRateLimitError as exc:
                post.status = "PENDING"
                self.session.commit()
                if attempt >= self.deps.retry_limit:
                    raise PublishAborted(
                        f"Post {post.sequence}: vẫn bị rate limit sau {attempt} lần",
                        "PARTIAL" if self._published_count() else "FAILED",
                    ) from exc
                wait = min(exc.retry_after, self.deps.max_backoff)
                self.deps.emit("rate_limited", f"Chờ {wait:.0f}s rồi thử lại post {post.sequence}")
                self.deps.sleeper(wait)
                continue
            except XAmbiguousError as exc:
                post.status = "UNKNOWN"
                post.error_message = str(exc)
                self.session.commit()
                found = self._reconcile(post)
                if found:
                    post.status = "PUBLISHED"
                    post.x_post_id = found
                    post.error_message = "Đã đối soát: post tồn tại trên X"
                    self.job.published_posts = self._published_count()
                    self.session.commit()
                    return found
                raise AmbiguousNeedsReview(
                    f"Post {post.sequence}: timeout và chưa tìm thấy trên X. "
                    "Kiểm tra thủ công trước khi tiếp tục.",
                    "UNKNOWN",
                ) from exc
            except XTransientError as exc:
                post.status = "PENDING"
                post.error_message = str(exc)
                self.session.commit()
                if attempt >= self.deps.retry_limit:
                    raise PublishAborted(
                        f"Post {post.sequence}: lỗi tạm thời sau {attempt} lần: {exc}",
                        "PARTIAL" if self._published_count() else "FAILED",
                    ) from exc
                wait = min(2.0**attempt, self.deps.max_backoff)
                self.deps.emit(
                    "retry",
                    f"Post {post.sequence} lỗi tạm thời, thử lại sau {wait:.0f}s",
                )
                self.deps.sleeper(wait)
                continue
            except (XAuthError, XPermissionError, XRequestError) as exc:
                post.status = "FAILED"
                post.error_message = str(exc)
                self.session.commit()
                raise PublishAborted(
                    str(exc),
                    "PARTIAL" if self._published_count() else "FAILED",
                ) from exc
            else:
                post.status = "PUBLISHED"
                post.x_post_id = str(post_id)
                post.x_created_at = self.deps.clock()
                post.error_message = None
                post.has_url = post.has_url or bool(_URL_RE.search(post.content))
                self._record_usage(bool(post.has_url))
                self.job.published_posts = self._published_count()
                self.session.commit()
                self.deps.emit("published", f"Post {post.sequence} -> {post_id}")
                return str(post_id)

        raise PublishAborted(
            f"Post {post.sequence}: hết số lần thử",
            "PARTIAL" if self._published_count() else "FAILED",
        )

    def run(self) -> str:
        posts = self._posts()
        if not posts:
            return self._finish("FAILED", "Job không có post nào")

        if self.job.status == "COMPLETED":
            return "COMPLETED"
        if self.job.status == "CANCELLED":
            return "CANCELLED"

        self.job.status = "PUBLISHING"
        self.job.error_message = None
        self.session.commit()

        parent_id: str | None = None
        for post in posts:
            if post.status == "PUBLISHED":
                parent_id = post.x_post_id or parent_id
                continue
            try:
                parent_id = self._publish_one(post, parent_id)
            except XAuthError as exc:
                return self._finish(
                    "PARTIAL" if self._published_count() else "FAILED",
                    f"Token X không dùng được: {exc}",
                )
            except PublishAborted as exc:
                return self._finish(exc.status, str(exc))
            except Exception as exc:
                log.exception("Lỗi không mong đợi khi publish job %s", self.job.id)
                return self._finish(
                    "PARTIAL" if self._published_count() else "FAILED",
                    f"Lỗi không mong đợi: {exc}",
                )

        return self._finish("COMPLETED", None)


def publish_job(job_id: str, deps: PublisherDeps) -> str:
    """Entry point cho worker: mở session riêng, publish, đóng."""
    with session_scope() as session:
        job = session.get(PublishingJob, job_id)
        if job is None:
            raise LookupError(f"Không tìm thấy job {job_id}")
        return ThreadPublisher(session, job, deps).run()
