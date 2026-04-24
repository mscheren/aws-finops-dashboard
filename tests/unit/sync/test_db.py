"""Unit tests for finops_dashboard.sync.db."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from finops_dashboard.sync.db import (
    ensure_schema,
    get_connection,
    get_last_sync,
    upsert_daily_costs,
    upsert_resource_costs,
    write_sync_log,
)

_NOW = datetime.now(UTC).isoformat()


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.db"
    ensure_schema(path)
    return path


class TestEnsureSchema:
    def test_creates_tables(self, db_path: Path) -> None:
        conn = sqlite3.connect(db_path)
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        conn.close()
        assert {"daily_costs", "resource_costs", "sync_log"}.issubset(tables)

    def test_idempotent(self, db_path: Path) -> None:
        ensure_schema(db_path)
        ensure_schema(db_path)


class TestUpsertDailyCosts:
    def test_inserts_row(self, db_path: Path) -> None:
        rows = [
            {
                "date": "2026-01-01",
                "service": "Amazon EC2",
                "usage_type": "BoxUsage",
                "blended_cost": 1.5,
                "unblended_cost": 1.4,
                "synced_at": _NOW,
            }
        ]
        with get_connection(db_path) as conn:
            count = upsert_daily_costs(conn, rows)
        assert count == 1

    def test_updates_on_conflict(self, db_path: Path) -> None:
        row = {
            "date": "2026-01-01",
            "service": "Amazon EC2",
            "usage_type": "BoxUsage",
            "blended_cost": 1.0,
            "unblended_cost": 0.9,
            "synced_at": _NOW,
        }
        with get_connection(db_path) as conn:
            upsert_daily_costs(conn, [row])
        row["blended_cost"] = 2.0
        with get_connection(db_path) as conn:
            upsert_daily_costs(conn, [row])
        with get_connection(db_path) as conn:
            result = conn.execute("SELECT blended_cost FROM daily_costs").fetchone()
        assert result["blended_cost"] == 2.0

    def test_empty_list_returns_zero(self, db_path: Path) -> None:
        with get_connection(db_path) as conn:
            assert upsert_daily_costs(conn, []) == 0


class TestUpsertResourceCosts:
    def test_inserts_row(self, db_path: Path) -> None:
        rows = [
            {
                "date": "2026-01-01",
                "service": "Amazon EC2",
                "usage_type": "N/A",
                "resource_id": "i-abc123",
                "blended_cost": 0.5,
                "unblended_cost": 0.4,
                "synced_at": _NOW,
            }
        ]
        with get_connection(db_path) as conn:
            count = upsert_resource_costs(conn, rows)
        assert count == 1

    def test_empty_list_returns_zero(self, db_path: Path) -> None:
        with get_connection(db_path) as conn:
            assert upsert_resource_costs(conn, []) == 0


class TestSyncLog:
    def test_write_and_read(self, db_path: Path) -> None:
        with get_connection(db_path) as conn:
            write_sync_log(conn, "my-profile", _NOW, "success")
        result = get_last_sync(db_path, "my-profile")
        assert result == _NOW

    def test_get_last_sync_returns_none_when_no_db(self, tmp_path: Path) -> None:
        result = get_last_sync(tmp_path / "nonexistent.db", "profile")
        assert result is None

    def test_get_last_sync_returns_none_when_only_error(self, db_path: Path) -> None:
        with get_connection(db_path) as conn:
            write_sync_log(conn, "my-profile", _NOW, "error", "something failed")
        result = get_last_sync(db_path, "my-profile")
        assert result is None
