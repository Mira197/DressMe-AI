"""Offline schema and attribute-contract regression tests for BO1 only."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
from sqlite3 import connect
from tempfile import TemporaryDirectory
from uuid import uuid4

import pytest
from pydantic import ValidationError

from ai.bo1_aya.bo1_aya_api import ReviewedAttributes
from ai.bo1_aya.bo1_aya_database import BO1Database, BO1_ROOT


def test_reviewed_season_and_optional_detail_vocabulary() -> None:
    accepted = ReviewedAttributes(category="shirt", season="all_seasons", pattern="solid",
                                  sleeve_length="long", closure="buttons")
    assert accepted.season == "all_seasons"
    assert ReviewedAttributes(category="jeans", season=None).season is None
    for field, value in (("season", "everyday"), ("pattern", "plaidish"),
                         ("sleeve_length", "medium"), ("closure", "magnetic")):
        with pytest.raises(ValidationError):
            ReviewedAttributes.model_validate({"category": "jacket", field: value})


def test_additive_sqlite_migration_preserves_existing_row_and_backup() -> None:
    cache = BO1_ROOT / ".cache" / "bo1_aya_dataset_cache"
    cache.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="bo1_aya_schema_", dir=cache) as temporary:
        path = Path(temporary) / "bo1_aya_legacy.sqlite3"
        garment_id = uuid4().hex
        with closing(connect(path)) as connection:
            connection.execute("CREATE TABLE bo1_aya_garments (garment_id VARCHAR(32) PRIMARY KEY, "
                               "user_id VARCHAR(32), request_id VARCHAR(32), category VARCHAR(80), "
                               "color VARCHAR(80), style VARCHAR(80), season VARCHAR(40), "
                               "image_uri VARCHAR(2048), attribute_provenance JSON, created_at DATETIME, "
                               "updated_at DATETIME, indexing_status VARCHAR(16), indexing_error VARCHAR(500), "
                               "embedding_sha256 VARCHAR(64), version INTEGER, deleted_at DATETIME, "
                               "deletion_sync_status VARCHAR(16))")
            connection.execute("INSERT INTO bo1_aya_garments (garment_id, category, season) VALUES (?, ?, ?)",
                               (garment_id, "shirt", "summer"))
            connection.commit()
        with BO1Database(path):
            with closing(connect(path)) as connection:
                columns = {row[1] for row in connection.execute("PRAGMA table_info('bo1_aya_garments')")}
                assert {"pattern", "sleeve_length", "closure"}.issubset(columns)
                assert connection.execute("SELECT category, season, pattern FROM bo1_aya_garments").fetchone() == (
                    "shirt", "summer", None)
        backups = list(Path(temporary).glob("bo1_aya_backup_*.sqlite3"))
        assert len(backups) == 1
        with closing(connect(backups[0])) as connection:
            assert connection.execute("SELECT category, season FROM bo1_aya_garments").fetchone() == (
                "shirt", "summer")
        with BO1Database(path):
            pass
        assert len(list(Path(temporary).glob("bo1_aya_backup_*.sqlite3"))) == 1
