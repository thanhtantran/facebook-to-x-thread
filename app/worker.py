"""Worker độc lập: nhận job từ SQLite, publish, cập nhật trạng thái.

Chạy tách khỏi web:  python -m app.worker
"""

from __future__ import annotations

import logging
import os
import socket
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import text

from app.config import ensure_data_dir, settings
from app.db import SessionLocal, init_db
from app.logging_setup import setup_logging
from app.models import PublishingJob
from app.publisher import PublisherDeps, ThreadPublisher
from app.services.accounts import AccountError, build_client

log = logging.getLogger("worker")

WORKER_ID = f"{socket.gethostname()}-{os.getpid()}"
LEASE_SECONDS = 900
HEARTBEAT_FILE = ensure_data_dir() / "worker.heartbeat"


def touch_heartbeat() -> None:
    HEARTBEAT_FILE.write_text(datetime.now(UTC).isoformat(), encoding="utf-8")


def worker_alive(max_age_seconds: int = 30) -> bool:
    try:
        age = time.time() - HEARTBEAT_FILE.stat().st_mtime
    except OSError:
        return False
    return age <= max_age_seconds


def _now() -> datetime:
    return datetime.now(UTC)


def claim_job(worker_id: str = WORKER_ID, lease_seconds: int = LEASE_SECONDS) -> str | None:
    """Nhận một job PENDING (hoặc job có lease đã hết hạn do worker chết)."""
    now = _now()
    expires = now + timedelta(seconds=lease_seconds)
    with SessionLocal() as session:
        row = session.execute(
            text(
                """
                UPDATE publishing_jobs
                   SET lease_owner = :owner,
                       lease_expires_at = :expires,
                       status = 'PUBLISHING'
                 WHERE id = (
                       SELECT id FROM publishing_jobs
                        WHERE stage = 'publish'
                          AND (status = 'PENDING'
                               OR (status = 'PUBLISHING'
                                   AND (lease_expires_at IS NULL OR lease_expires_at < :now)))
                        ORDER BY created_at
                        LIMIT 1)
                   AND (lease_owner IS NULL OR lease_expires_at < :now)
             RETURNING id
                """
            ),
            {"owner": worker_id, "expires": expires, "now": now},
        ).first()
        session.commit()
        return row[0] if row else None


def release_job(job_id: str) -> None:
    with SessionLocal() as session:
        session.execute(
            text(
                "UPDATE publishing_jobs SET lease_owner = NULL, lease_expires_at = NULL "
                "WHERE id = :id"
            ),
            {"id": job_id},
        )
        session.commit()


def process_job(
    job_id: str,
    *,
    client=None,
    user_id: str | None = None,
    retry_limit: int | None = None,
    sleeper=time.sleep,
) -> str:
    """Publish một job. `client` cho phép test truyền fake client."""
    with SessionLocal() as session:
        job = session.get(PublishingJob, job_id)
        if job is None:
            raise LookupError(f"Không tìm thấy job {job_id}")
        if client is None:
            try:
                client, user_id = build_client(session)
            except AccountError as exc:
                job.status = "FAILED"
                job.error_message = str(exc)
                job.lease_owner = None
                job.lease_expires_at = None
                session.commit()
                log.warning("Job %s không publish được: %s", job_id, exc)
                return "FAILED"

        deps = PublisherDeps(
            client=client,
            user_id=user_id,
            retry_limit=retry_limit or setting_retry_limit(session),
            sleeper=sleeper,
            on_event=lambda event, message: log.info("[%s] %s: %s", job_id, event, message),
        )
        try:
            return ThreadPublisher(session, job, deps).run()
        finally:
            job.lease_owner = None
            job.lease_expires_at = None
            session.commit()
            if client is not None and hasattr(client, "close"):
                try:
                    client.close()
                except Exception:
                    log.debug("Đóng X client thất bại", exc_info=True)


def setting_retry_limit(session) -> int:
    from app.db import get_settings_row

    return get_settings_row(session).retry_limit or settings.worker_retry_limit


def main() -> None:
    setup_logging()
    init_db()
    Path(ensure_data_dir()).mkdir(parents=True, exist_ok=True)
    log.info("Worker %s bắt đầu, poll %ss", WORKER_ID, settings.worker_poll_interval)
    while True:
        touch_heartbeat()
        try:
            job_id = claim_job()
            if not job_id:
                time.sleep(settings.worker_poll_interval)
                continue
            log.info("Nhận job %s", job_id)
            status = process_job(job_id)
            log.info("Job %s -> %s", job_id, status)
        except KeyboardInterrupt:
            log.info("Worker dừng theo yêu cầu")
            return
        except Exception:
            log.exception("Lỗi vòng lặp worker")
            time.sleep(max(2, settings.worker_poll_interval))


if __name__ == "__main__":
    main()
