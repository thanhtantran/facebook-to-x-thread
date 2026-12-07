"""Khởi tạo .env cho lần chạy đầu tiên.

    python -m scripts.bootstrap
    python -m scripts.bootstrap --password "mat-khau-cua-ban"

Sinh APP_SECRET_KEY, ENCRYPTION_KEY và ADMIN_PASSWORD_HASH. Nếu không truyền
mật khẩu, script sinh mật khẩu ngẫu nhiên và in ra đúng một lần.
"""

from __future__ import annotations

import argparse
import base64
import os
import secrets
import sys
from pathlib import Path

from app.security import hash_password

ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT / ".env"

TEMPLATE = """APP_ENV=development
APP_SECRET_KEY={secret}
APP_BASE_URL=http://127.0.0.1:8000

DATABASE_URL=sqlite:///./data/app.db

ADMIN_USERNAME=admin
ADMIN_PASSWORD_HASH={password_hash}

ENCRYPTION_KEY={encryption_key}

X_CLIENT_ID=
X_CLIENT_SECRET=
X_REDIRECT_URI=http://127.0.0.1:8000/x/callback

MAX_X_CHARACTERS=280
THREAD_NUMBERING=true
AUTO_PUBLISH=true
WORKER_POLL_INTERVAL=2
WORKER_RETRY_LIMIT=5

COST_WARN_USD=0.50

WORKER_INLINE=false
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tạo .env lần đầu")
    parser.add_argument("--password", help="Mật khẩu đăng nhập (bỏ trống để sinh tự động)")
    parser.add_argument("--force", action="store_true", help="Ghi đè .env đã có")
    args = parser.parse_args(argv)

    if ENV_PATH.exists() and not args.force:
        print(f"{ENV_PATH} đã tồn tại. Dùng --force để ghi đè.", file=sys.stderr)
        return 1

    password = args.password or secrets.token_urlsafe(9)
    if len(password) < 8:
        print("Mật khẩu phải dài ít nhất 8 ký tự.", file=sys.stderr)
        return 1

    content = TEMPLATE.format(
        secret=secrets.token_urlsafe(48),
        password_hash=hash_password(password),
        encryption_key=base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"),
    )
    ENV_PATH.write_text(content, encoding="utf-8")
    print(f"Đã tạo {ENV_PATH}")
    print(f"Đăng nhập: admin / {password}")
    print("Đổi mật khẩu: python -m scripts.create_admin --password \"...\" rồi cập nhật .env")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
