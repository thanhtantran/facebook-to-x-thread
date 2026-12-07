"""Mô hình dữ liệu (SQLAlchemy 2)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Setting(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ai_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    #: Endpoint tương thích OpenAI (``.../v1`` hoặc URL đầy đủ tới ``chat/completions``).
    llm_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    #: Khoá API đã mã hoá AES-256-GCM; None khi máy chủ nội bộ không cần khoá.
    llm_api: Mapped[str | None] = mapped_column(Text, nullable=True)
    llm_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    #: None = dùng giá trị nền từ .env (LLM_MAX_TOKENS / LLM_REASONING_EFFORT).
    llm_max_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    llm_reasoning_effort: Mapped[str | None] = mapped_column(String(16), nullable=True)
    numbering_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    max_characters: Mapped[int] = mapped_column(Integer, default=280)
    auto_publish: Mapped[bool] = mapped_column(Boolean, default=False)
    retry_limit: Mapped[int] = mapped_column(Integer, default=5)
    link_policy: Mapped[str] = mapped_column(String(32), default="keep")
    cost_warn_usd: Mapped[float] = mapped_column(Float, default=0.50)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class SocialAccount(Base):
    __tablename__ = "social_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(32), default="x")
    account_id: Mapped[str] = mapped_column(String(64))
    username: Mapped[str] = mapped_column(String(128))
    access_token: Mapped[str] = mapped_column(Text)  # đã mã hoá
    refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)  # đã mã hoá
    token_scopes: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_refreshed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SourcePost(Base):
    __tablename__ = "source_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    canonical_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_post_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    author: Mapped[str | None] = mapped_column(String(255), nullable=True)
    fetch_method: Mapped[str] = mapped_column(String(32), default="manual")
    fetch_status: Mapped[str] = mapped_column(String(32), default="success")
    is_manual: Mapped[bool] = mapped_column(Boolean, default=True)
    fetch_warnings: Mapped[str | None] = mapped_column(Text, nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    jobs: Mapped[list[PublishingJob]] = relationship(back_populates="source")


class PublishingJob(Base):
    __tablename__ = "publishing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source_post_id: Mapped[int] = mapped_column(ForeignKey("source_posts.id"))
    processed_content: Mapped[str] = mapped_column(Text)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="PENDING", index=True)
    stage: Mapped[str] = mapped_column(String(16), default="publish")
    total_posts: Mapped[int] = mapped_column(Integer, default=0)
    published_posts: Mapped[int] = mapped_column(Integer, default=0)
    numbering: Mapped[bool] = mapped_column(Boolean, default=True)
    max_characters: Mapped[int] = mapped_column(Integer, default=280)
    fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    actual_cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    lease_owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    source: Mapped[SourcePost] = relationship(back_populates="jobs")
    posts: Mapped[list[ThreadPost]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
        order_by="ThreadPost.sequence",
    )

    # Ghi chú: fingerprint KHÔNG đặt UNIQUE ở DB vì tính năng "Đăng lại" cố ý
    # tạo job thứ hai cùng nội dung. Chống trùng được kiểm tra ở tầng ứng dụng
    # (services.jobs.create_job) để còn trả về được job cũ cho người dùng.


class ThreadPost(Base):
    __tablename__ = "thread_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("publishing_jobs.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    weighted_length: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    x_post_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    parent_x_post_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    text_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    has_url: Mapped[bool] = mapped_column(Boolean, default=False)
    attempt_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    x_created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    job: Mapped[PublishingJob] = relationship(back_populates="posts")


class ActivityLog(Base):
    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    event: Mapped[str] = mapped_column(String(64))
    level: Mapped[str] = mapped_column(String(16), default="info")
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApiUsage(Base):
    __tablename__ = "api_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(128))
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    job_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
