"""Unit tests for finops_dashboard.dashboard.data."""

from datetime import UTC, datetime
from pathlib import Path

from finops_dashboard.config import AccountConfig
from finops_dashboard.dashboard.data import (
    get_last_sync_times,
    get_monthly_totals,
    get_resource_detail,
    get_service_breakdown,
    get_usage_type_breakdown,
    get_weekly_totals,
)
from finops_dashboard.sync.db import (
    ensure_schema,
    get_connection,
    upsert_daily_costs,
    upsert_resource_costs,
    write_sync_log,
)

_NOW = datetime.now(UTC).isoformat()


def _make_account(name: str, db_path: Path) -> AccountConfig:
    """Return an AccountConfig pointing to a specific db_path."""
    account = AccountConfig(name=name, profile="test")
    account.db_path = db_path
    return account


def _seed_daily(db_path: Path, rows: list[dict]) -> None:
    ensure_schema(db_path)
    with get_connection(db_path) as conn:
        upsert_daily_costs(conn, rows)


def _seed_resources(db_path: Path, rows: list[dict]) -> None:
    ensure_schema(db_path)
    with get_connection(db_path) as conn:
        upsert_resource_costs(conn, rows)


class TestGetWeeklyTotals:
    def test_returns_data(self, tmp_path: Path) -> None:
        db = tmp_path / "acc.db"
        _seed_daily(
            db,
            [
                {
                    "date": "2026-04-01",
                    "service": "EC2",
                    "usage_type": "BoxUsage",
                    "blended_cost": 10.0,
                    "unblended_cost": 9.0,
                    "synced_at": _NOW,
                },
                {
                    "date": "2026-04-08",
                    "service": "S3",
                    "usage_type": "StorageUsage",
                    "blended_cost": 5.0,
                    "unblended_cost": 4.5,
                    "synced_at": _NOW,
                },
            ],
        )
        account = _make_account("acc", db)
        df = get_weekly_totals([account], "2026-04-01", "2026-04-10")
        assert not df.empty
        assert "account" in df.columns
        assert (df["account"] == "acc").all()

    def test_empty_when_no_db(self, tmp_path: Path) -> None:
        account = _make_account("missing", tmp_path / "missing.db")
        df = get_weekly_totals([account], "2026-01-01", "2026-01-31")
        assert df.empty


class TestGetMonthlyTotals:
    def test_aggregates_by_month(self, tmp_path: Path) -> None:
        db = tmp_path / "acc.db"
        _seed_daily(
            db,
            [
                {
                    "date": "2026-03-15",
                    "service": "EC2",
                    "usage_type": "BoxUsage",
                    "blended_cost": 20.0,
                    "unblended_cost": 18.0,
                    "synced_at": _NOW,
                },
                {
                    "date": "2026-04-05",
                    "service": "EC2",
                    "usage_type": "BoxUsage",
                    "blended_cost": 8.0,
                    "unblended_cost": 7.0,
                    "synced_at": _NOW,
                },
            ],
        )
        account = _make_account("acc", db)
        df = get_monthly_totals([account], "2026-03-01", "2026-04-30")
        assert set(df["month"].tolist()) == {"2026-03", "2026-04"}


class TestGetServiceBreakdown:
    def test_sorted_descending(self, tmp_path: Path) -> None:
        db = tmp_path / "acc.db"
        _seed_daily(
            db,
            [
                {
                    "date": "2026-04-01",
                    "service": "S3",
                    "usage_type": "Storage",
                    "blended_cost": 2.0,
                    "unblended_cost": 1.8,
                    "synced_at": _NOW,
                },
                {
                    "date": "2026-04-01",
                    "service": "EC2",
                    "usage_type": "BoxUsage",
                    "blended_cost": 10.0,
                    "unblended_cost": 9.0,
                    "synced_at": _NOW,
                },
            ],
        )
        account = _make_account("acc", db)
        df = get_service_breakdown(account, "2026-04-01", "2026-04-30")
        assert df.iloc[0]["service"] == "EC2"


class TestGetUsageTypeBreakdown:
    def test_filters_by_service(self, tmp_path: Path) -> None:
        db = tmp_path / "acc.db"
        _seed_daily(
            db,
            [
                {
                    "date": "2026-04-01",
                    "service": "EC2",
                    "usage_type": "BoxUsage",
                    "blended_cost": 5.0,
                    "unblended_cost": 4.5,
                    "synced_at": _NOW,
                },
                {
                    "date": "2026-04-01",
                    "service": "S3",
                    "usage_type": "StorageUsage",
                    "blended_cost": 1.0,
                    "unblended_cost": 0.9,
                    "synced_at": _NOW,
                },
            ],
        )
        account = _make_account("acc", db)
        df = get_usage_type_breakdown(account, "2026-04-01", "2026-04-30", "EC2")
        assert (df["usage_type"] == "BoxUsage").all()


class TestGetResourceDetail:
    def test_returns_resource_rows(self, tmp_path: Path) -> None:
        db = tmp_path / "acc.db"
        _seed_resources(
            db,
            [
                {
                    "date": "2026-04-01",
                    "service": "EC2",
                    "usage_type": "N/A",
                    "resource_id": "i-abc",
                    "blended_cost": 3.0,
                    "unblended_cost": 2.8,
                    "synced_at": _NOW,
                },
            ],
        )
        account = _make_account("acc", db)
        df = get_resource_detail(account, "2026-04-01", "2026-04-30", "EC2")
        assert len(df) == 1
        assert df.iloc[0]["resource_id"] == "i-abc"

    def test_empty_when_no_resource_data(self, tmp_path: Path) -> None:
        account = _make_account("missing", tmp_path / "missing.db")
        df = get_resource_detail(account, "2026-04-01", "2026-04-30", "EC2")
        assert df.empty


class TestGetLastSyncTimes:
    def test_returns_none_for_unsynced(self, tmp_path: Path) -> None:
        account = _make_account("new", tmp_path / "new.db")
        result = get_last_sync_times([account])
        assert result["new"] is None

    def test_returns_timestamp_after_sync(self, tmp_path: Path) -> None:
        db = tmp_path / "synced.db"
        ensure_schema(db)
        with get_connection(db) as conn:
            write_sync_log(conn, "test", _NOW, "success")
        account = _make_account("synced", db)
        result = get_last_sync_times([account])
        assert result["synced"] == _NOW
