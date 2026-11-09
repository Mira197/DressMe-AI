"""Explicit, BO1-local SQLite lifecycle with transactional sessions."""

from __future__ import annotations

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from sqlite3 import connect
from typing import Iterator

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import Session, sessionmaker

from ai.bo1_aya.bo1_aya_models import BO1Base, FashionReview


BO1_ROOT = Path(__file__).resolve().parent
DEFAULT_SQLITE_PATH = BO1_ROOT / ".cache" / "bo1_aya_wardrobe.sqlite3"


class BO1Database:
    """Owns one BO1 SQLite engine; construction performs no I/O."""

    def __init__(self, path: Path = DEFAULT_SQLITE_PATH) -> None:
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(BO1_ROOT) or not resolved.name.startswith("bo1_aya_") or resolved.suffix != ".sqlite3":
            raise ValueError("SQLite path must be a bo1_aya_*.sqlite3 file inside BO1")
        self.path = resolved
        self._engine: Engine | None = None
        self._session_factory: sessionmaker[Session] | None = None

    def initialize(self) -> BO1Database:
        if self._engine is not None:
            return self
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Back up an existing BO1 database before any additive schema change.
        # SQLite's backup API also captures databases using WAL mode correctly.
        if self.path.is_file():
            with closing(connect(self.path)) as source:
                columns = {row[1] for row in source.execute("PRAGMA table_info('bo1_aya_garments')")}
                has_fashion = source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bo1_aya_fashion_reviews'").fetchone() is not None
                required = {"version", "deleted_at", "deletion_sync_status", "pattern", "sleeve_length", "closure"}
                if columns and (not required.issubset(columns) or not has_fashion):
                    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
                    backup_path = self.path.with_name(f"bo1_aya_backup_{self.path.stem}_{stamp}.sqlite3")
                    with closing(connect(backup_path)) as destination:
                        source.backup(destination)
        engine = create_engine(URL.create("sqlite+pysqlite", database=str(self.path)), future=True)
        @event.listens_for(engine, "connect")
        def enforce_foreign_keys(dbapi_connection, _):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()
        try:
            # BO1-only additive migration for databases created before confirmation support.
            with engine.begin() as connection:
                columns = {row[1] for row in connection.exec_driver_sql("PRAGMA table_info('bo1_aya_garments')")}
                if columns:
                    for name, ddl in (
                        ("version", "ALTER TABLE bo1_aya_garments ADD COLUMN version INTEGER NOT NULL DEFAULT 1"),
                        ("deleted_at", "ALTER TABLE bo1_aya_garments ADD COLUMN deleted_at DATETIME"),
                        ("deletion_sync_status", "ALTER TABLE bo1_aya_garments ADD COLUMN deletion_sync_status VARCHAR(16)"),
                        ("pattern", "ALTER TABLE bo1_aya_garments ADD COLUMN pattern VARCHAR(40)"),
                        ("sleeve_length", "ALTER TABLE bo1_aya_garments ADD COLUMN sleeve_length VARCHAR(40)"),
                        ("closure", "ALTER TABLE bo1_aya_garments ADD COLUMN closure VARCHAR(40)"),
                    ):
                        if name not in columns:
                            connection.exec_driver_sql(ddl)
            with engine.begin() as connection:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                BO1Base.metadata.create_all(connection)
                columns = {column["name"] for column in inspect(connection).get_columns(FashionReview.__tablename__)}
                indexes = {index["name"]: index for index in inspect(connection).get_indexes(FashionReview.__tablename__)}
                if (not set(FashionReview.__table__.columns.keys()).issubset(columns)
                        or not indexes.get("bo1_aya_uq_pending_fashion", {}).get("unique")):
                    raise RuntimeError("BO1 Fashion review schema is incompatible; no destructive migration attempted")
        except Exception:
            engine.dispose()
            raise
        self._engine = engine
        self._session_factory = sessionmaker(engine, expire_on_commit=False)
        return self

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[Session]:
        if self._session_factory is None:
            raise RuntimeError("BO1 database is closed; call initialize()")
        if immediate:
            # Serialize review/decision writers before any ownership/version read.
            with self._engine.connect() as connection:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                with Session(bind=connection, expire_on_commit=False) as session:
                    try:
                        yield session
                        session.flush()
                        connection.commit()
                    except BaseException:
                        connection.rollback()
                        raise
            return
        with self._session_factory.begin() as session:
            yield session

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None
            self._session_factory = None

    def __enter__(self) -> BO1Database:
        return self.initialize()

    def __exit__(self, *_: object) -> None:
        self.close()
