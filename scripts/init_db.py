"""Tạo database và bản ghi settings mặc định."""

from __future__ import annotations

from app.db import init_db
from app.logging_setup import setup_logging

if __name__ == "__main__":
    setup_logging()
    init_db()
    print("Đã khởi tạo database.")
