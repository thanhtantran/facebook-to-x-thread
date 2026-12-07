"""Configuration loaded from environment (and an optional .env file)."""

from __future__ import annotations

import base64
import math
import os
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

#: Mức suy luận hợp lệ của API tương thích OpenAI.
REASONING_EFFORTS = ("minimal", "low", "medium", "high")
DEFAULT_LLM_MAX_TOKENS = 1024
DEFAULT_LLM_REASONING_EFFORT = "low"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader: KEY=VALUE lines, # comments, no interpolation."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        # Real environment always wins over .env
        os.environ.setdefault(key, value)


_load_dotenv(PROJECT_ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return int(raw)


def _float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return float(raw)


def _effort(raw: str | None, default: str) -> str:
    value = (raw or "").strip().lower()
    return value if value in REASONING_EFFORTS else default


def resolve_executable(value: str) -> str | None:
    """Trả đường dẫn của executable dùng được, hoặc None nếu không tìm thấy.

    Trên POSIX (Linux/Orange Pi) dùng nguyên `shutil.which` để giữ đúng ngữ nghĩa
    stdlib, kể cả kiểm tra quyền thực thi. Nhánh Windows chỉ phục vụ chạy test cục
    bộ: ở đó `shutil.which` bỏ qua file không có đuôi, vốn là dạng entrypoint
    Python của twitter-cli.
    """
    if not value or not value.strip():
        return None
    if os.name == "nt":
        candidate = Path(value).expanduser()
        if candidate.is_file():
            return str(candidate)
    return shutil.which(value)


@dataclass(frozen=True)
class Settings:
    env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    secret_key: str = field(default_factory=lambda: os.getenv("APP_SECRET_KEY", ""))
    base_url: str = field(
        default_factory=lambda: os.getenv("APP_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    )

    database_url: str = field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./data/app.db")
    )

    admin_username: str = field(default_factory=lambda: os.getenv("ADMIN_USERNAME", "admin"))
    admin_password_hash: str = field(
        default_factory=lambda: os.getenv("ADMIN_PASSWORD_HASH", "")
    )

    encryption_key: str = field(default_factory=lambda: os.getenv("ENCRYPTION_KEY", ""))

    x_backend: str = field(default_factory=lambda: os.getenv("X_BACKEND", "api"))
    twitter_bin: str = field(default_factory=lambda: os.getenv("TWITTER_BIN", "twitter"))
    twitter_auth_token: str = field(
        default_factory=lambda: os.getenv("TWITTER_AUTH_TOKEN", ""), repr=False
    )
    twitter_ct0: str = field(default_factory=lambda: os.getenv("TWITTER_CT0", ""), repr=False)
    twitter_username: str = field(default_factory=lambda: os.getenv("TWITTER_USERNAME", ""))
    twitter_timeout: float = field(default_factory=lambda: _float("TWITTER_TIMEOUT", 60))

    def cli_problems(self) -> list[str]:
        problems = []
        if not self.twitter_auth_token.strip() or not self.twitter_ct0.strip():
            problems.append("TWITTER_AUTH_TOKEN and TWITTER_CT0 are required")
        if not re.fullmatch(r"[A-Za-z0-9_]{1,15}", self.twitter_username):
            problems.append("TWITTER_USERNAME must be a handle without @ (1–15 characters)")
        if not math.isfinite(self.twitter_timeout) or not 1 <= self.twitter_timeout <= 120:
            problems.append("TWITTER_TIMEOUT must be between 1 and 120 seconds")
        if not self.twitter_bin or not resolve_executable(self.twitter_bin):
            problems.append("TWITTER_BIN executable not found")
        return problems

    x_client_id: str = field(default_factory=lambda: os.getenv("X_CLIENT_ID", ""))
    x_client_secret: str = field(default_factory=lambda: os.getenv("X_CLIENT_SECRET", ""))
    x_redirect_uri: str = field(
        default_factory=lambda: os.getenv("X_REDIRECT_URI", "http://127.0.0.1:8000/x/callback")
    )

    # Giá trị nền cho phần AI: Cài đặt trong web (bảng settings) được ưu tiên;
    # .env chỉ dùng khi người dùng chưa lưu gì, nhờ vậy cấu hình vẫn “thấy” được ở .env.
    llm_url: str = field(default_factory=lambda: os.getenv("LLM_URL", "").strip())
    llm_api: str = field(default_factory=lambda: os.getenv("LLM_API", ""), repr=False)
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "").strip())
    llm_max_tokens: int = field(
        default_factory=lambda: _int("LLM_MAX_TOKENS", DEFAULT_LLM_MAX_TOKENS)
    )
    llm_reasoning_effort: str = field(
        default_factory=lambda: _effort(
            os.getenv("LLM_REASONING_EFFORT"), DEFAULT_LLM_REASONING_EFFORT
        )
    )

    max_characters: int = field(default_factory=lambda: _int("MAX_X_CHARACTERS", 280))
    numbering: bool = field(default_factory=lambda: _bool("THREAD_NUMBERING", True))
    auto_publish: bool = field(default_factory=lambda: _bool("AUTO_PUBLISH", False))
    worker_poll_interval: int = field(default_factory=lambda: _int("WORKER_POLL_INTERVAL", 2))
    worker_retry_limit: int = field(default_factory=lambda: _int("WORKER_RETRY_LIMIT", 5))
    worker_inline: bool = field(default_factory=lambda: _bool("WORKER_INLINE", False))

    cost_warn_usd: float = field(default_factory=lambda: _float("COST_WARN_USD", 0.50))

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    def encryption_key_bytes(self) -> bytes:
        raw = self.encryption_key.strip()
        if not raw:
            raise RuntimeError(
                "ENCRYPTION_KEY is not set. Generate one with: python -m scripts.gen_key"
            )
        try:
            key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        except Exception as exc:
            raise RuntimeError("ENCRYPTION_KEY must be base64-encoded") from exc
        if len(key) != 32:
            raise RuntimeError(
                f"ENCRYPTION_KEY must decode to 32 bytes, got {len(key)}"
            )
        return key

    def validate(self) -> list[str]:
        """Problems that make the app unusable; empty list means OK."""
        problems: list[str] = []
        if self.x_backend not in {"api", "twitter_cli"}:
            problems.append("X_BACKEND must be api or twitter_cli")
        if self.x_backend == "twitter_cli":
            problems.extend(self.cli_problems())
        if not self.secret_key:
            problems.append("APP_SECRET_KEY is empty")
        if not self.admin_password_hash:
            problems.append("ADMIN_PASSWORD_HASH is empty")
        if self.env == "production" and not self.encryption_key:
            problems.append("ENCRYPTION_KEY is empty")
        if self.max_characters <= 0:
            problems.append("MAX_X_CHARACTERS must be positive")
        if not 16 <= self.llm_max_tokens <= 8192:
            problems.append("LLM_MAX_TOKENS must be between 16 and 8192")
        if self.llm_reasoning_effort not in REASONING_EFFORTS:
            problems.append(f"LLM_REASONING_EFFORT must be one of {', '.join(REASONING_EFFORTS)}")
        return problems


settings = Settings()


def ensure_data_dir() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return DATA_DIR
