"""Tạo mật khẩu cho tài khoản quản trị.

    python -m scripts.create_admin
    python -m scripts.create_admin --password "mat-khau-cua-ban"

In ra dòng ADMIN_PASSWORD_HASH=... để dán vào .env.
Không lưu mật khẩu gốc ở bất kỳ đâu.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from app.security import hash_password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tạo hash mật khẩu quản trị")
    parser.add_argument("--password", help="Mật khẩu (bỏ trống để nhập ẩn)")
    args = parser.parse_args(argv)

    password = args.password
    if not password:
        password = getpass.getpass("Mật khẩu mới: ")
        confirm = getpass.getpass("Nhập lại: ")
        if password != confirm:
            print("Hai lần nhập không khớp.", file=sys.stderr)
            return 1
    if len(password) < 8:
        print("Mật khẩu phải dài ít nhất 8 ký tự.", file=sys.stderr)
        return 1

    print(f"ADMIN_PASSWORD_HASH={hash_password(password)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
