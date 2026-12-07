"""Kết nối SQLite, tạo schema, phiên làm việc."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import Base, Setting


def _prepare_sqlite_path(url: str) -> None:
    if not url.startswith("sqlite"):
        return
    raw = url.split("///")[-1]
    if raw in {"", ":memory:"}:
        return
    path = Path(raw)
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)


_prepare_sqlite_path(settings.database_url)

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine: Engine = create_engine(
    settings.database_url,
    future=True,
    connect_args=connect_args,
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _record):
    # WAL cho phép web và worker cùng đọc/ghi; busy_timeout tránh lỗi "database is locked".
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


#: Cột thêm sau khi đã có bản cài đầu tiên. Không có Alembic trong dự án nên
#: ``init_db`` tự bổ sung cột còn thiếu — chỉ áp dụng cho kiểu cột nullable, an toàn
#: với dữ liệu đang có.
_ADDED_COLUMNS: dict[str, list[tuple[str, str]]] = {
    "settings": [
        ("llm_url", "VARCHAR(500)"),
        ("llm_api", "TEXT"),
        ("llm_model", "VARCHAR(128)"),
        ("llm_max_tokens", "INTEGER"),
        ("llm_reasoning_effort", "VARCHAR(16)"),
    ],
}


def _ensure_columns() -> None:
    """Thêm cột mới vào bảng đã tồn tại (SQLite lẫn PostgreSQL)."""

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.begin() as connection:
        for table, columns in _ADDED_COLUMNS.items():
            if table not in tables:
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, ddl in columns:
                if name in existing:
                    continue
                connection.execute(
                    text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")
                )


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_columns()
    with session_scope() as session:
        if session.get(Setting, 1) is None:
            session.add(
                Setting(
                    id=1,
                    numbering_enabled=settings.numbering,
                    max_characters=settings.max_characters,
                    auto_publish=settings.auto_publish,
                    retry_limit=settings.worker_retry_limit,
                    cost_warn_usd=settings.cost_warn_usd,
                    # .env khai đủ LLM_URL + LLM_MODEL thì AI bật sẵn cho bản cài mới;
                    # người dùng vẫn tắt/mở được trong Cài đặt.
                    ai_enabled=bool(settings.llm_url and settings.llm_model),
                )
            )


def get_settings_row(session: Session) -> Setting:
    row = session.get(Setting, 1)
    if row is None:
        row = Setting(id=1)
        session.add(row)
        session.flush()
    return row
