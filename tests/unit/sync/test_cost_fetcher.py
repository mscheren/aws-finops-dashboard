"""Unit tests for finops_dashboard.sync.cost_fetcher."""

from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from finops_dashboard.config import AccountConfig
from finops_dashboard.sync.cost_fetcher import (
    _date_range,
    _parse_daily_costs,
    _parse_resource_costs,
    sync_account,
)
from finops_dashboard.sync.db import ensure_schema, get_connection

_CE_RESPONSE = {
    "ResultsByTime": [
        {
            "TimePeriod": {"Start": "2026-01-01", "End": "2026-01-02"},
            "Groups": [
                {
                    "Keys": ["Amazon EC2", "BoxUsage:t3.medium"],
                    "Metrics": {
                        "BlendedCost": {"Amount": "1.23"},
                        "UnblendedCost": {"Amount": "1.10"},
                    },
                }
            ],
        }
    ]
}

_RESOURCE_RESPONSE = {
    "ResultsByTime": [
        {
            "TimePeriod": {"Start": "2026-01-01", "End": "2026-01-02"},
            "Groups": [
                {
                    "Keys": ["Amazon EC2", "i-abc123"],
                    "Metrics": {
                        "BlendedCost": {"Amount": "0.50"},
                        "UnblendedCost": {"Amount": "0.45"},
                    },
                }
            ],
        }
    ]
}


class TestDateRange:
    def test_defaults_to_n_days(self) -> None:
        start, end = _date_range(30, None)
        start_date = date.fromisoformat(start)
        end_date = date.fromisoformat(end)
        assert end_date == date.today()
        assert (end_date - start_date).days == 30

    def test_uses_last_sync(self) -> None:
        last_sync = (date.today() - timedelta(days=3)).isoformat() + "T00:00:00+00:00"
        start, end = _date_range(30, last_sync)
        assert date.fromisoformat(start) == date.today() - timedelta(days=4)

    def test_invalid_last_sync_falls_back(self) -> None:
        start, end = _date_range(10, "not-a-date")
        assert (date.fromisoformat(end) - date.fromisoformat(start)).days == 10


class TestParseDailyCosts:
    def test_parses_groups(self) -> None:
        rows = _parse_daily_costs(_CE_RESPONSE["ResultsByTime"], "2026-01-01T00:00:00")
        assert len(rows) == 1
        row = rows[0]
        assert row["date"] == "2026-01-01"
        assert row["service"] == "Amazon EC2"
        assert row["usage_type"] == "BoxUsage:t3.medium"
        assert row["blended_cost"] == pytest.approx(1.23)
        assert row["unblended_cost"] == pytest.approx(1.10)

    def test_handles_empty_groups(self) -> None:
        results = [{"TimePeriod": {"Start": "2026-01-01"}, "Groups": []}]
        assert _parse_daily_costs(results, "ts") == []


class TestParseResourceCosts:
    def test_parses_groups(self) -> None:
        rows = _parse_resource_costs(_RESOURCE_RESPONSE["ResultsByTime"], "2026-01-01T00:00:00")
        assert len(rows) == 1
        assert rows[0]["resource_id"] == "i-abc123"
        assert rows[0]["blended_cost"] == pytest.approx(0.50)


class TestSyncAccount:
    def test_sync_writes_data(self, tmp_path: Path) -> None:
        account = AccountConfig(name="test-account", profile="test-profile")
        account.db_path = tmp_path / "test-account.db"

        ce_mock = MagicMock()
        ce_mock.get_cost_and_usage.return_value = {**_CE_RESPONSE, "NextPageToken": None}
        ce_mock.get_cost_and_usage_with_resources.return_value = {**_RESOURCE_RESPONSE, "NextPageToken": None}

        with patch("finops_dashboard.sync.cost_fetcher._ce_client", return_value=ce_mock):
            sync_account(account, days=7, last_sync=None)

        assert account.db_path.exists()
        ensure_schema(account.db_path)
        with get_connection(account.db_path) as conn:
            daily_count = conn.execute("SELECT COUNT(*) FROM daily_costs").fetchone()[0]
            resource_count = conn.execute("SELECT COUNT(*) FROM resource_costs").fetchone()[0]
            log_count = conn.execute("SELECT COUNT(*) FROM sync_log WHERE status='success'").fetchone()[0]
        assert daily_count == 1
        assert resource_count == 1
        assert log_count == 1
