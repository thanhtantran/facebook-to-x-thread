"""Ghi log có che thông tin nhạy cảm."""

from __future__ import annotations

import logging
import re

SECRET_PATTERN = re.compile(
    r"(access_token|refresh_token|token|password|authorization|client_secret|bearer)"
    r"(['\"]?\s*[:=]\s*['\"]?)([^\s'\",}]+)",
    re.IGNORECASE,
)


def redact(text: str) -> str:
    """Che mọi giá trị đi kèm tên khoá nhạy cảm."""
    return SECRET_PATTERN.sub(lambda m: f"{m.group(1)}{m.group(2)}***", text)


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if record.args:
            record.args = tuple(
                redact(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        return True


def setup_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s | %(message)s")
    )
    handler.addFilter(RedactingFilter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
