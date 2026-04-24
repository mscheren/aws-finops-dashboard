"""Unit tests for finops_dashboard.sync.cli."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from finops_dashboard import config as cfg
from finops_dashboard.sync import cli


def _write_accounts(tmp_path: Path, accounts: list[dict]) -> Path:
    path = tmp_path / "accounts.yaml"
    path.write_text(yaml.dump({"accounts": accounts}))
    return path


class TestCli:
    def test_exits_1_when_no_accounts_file(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", tmp_path / "missing.yaml")
        monkeypatch.setattr(cfg, "_EXAMPLE_FILE", tmp_path / "accounts.example.yaml")
        with pytest.raises(SystemExit) as exc_info, patch("sys.argv", ["finops-sync"]):
            cli.main()
        assert exc_info.value.code == 1

    def test_exits_1_when_unknown_account(self, tmp_path: Path, monkeypatch) -> None:
        accounts_file = _write_accounts(tmp_path, [{"name": "dev", "profile": "default"}])
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", accounts_file)
        with pytest.raises(SystemExit) as exc_info, patch("sys.argv", ["finops-sync", "--account", "unknown"]):
            cli.main()
        assert exc_info.value.code == 1

    def test_syncs_all_accounts(self, tmp_path: Path, monkeypatch) -> None:
        accounts_file = _write_accounts(
            tmp_path, [{"name": "dev", "profile": "default"}, {"name": "prod", "profile": "prod"}]
        )
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", accounts_file)
        monkeypatch.setattr(cfg, "_DATA_DIR", tmp_path)

        sync_mock = MagicMock()
        with (
            patch("finops_dashboard.sync.cli.sync_account", sync_mock),
            patch("finops_dashboard.sync.cli.get_last_sync", return_value=None),
            patch("sys.argv", ["finops-sync", "--account", "all"]),
        ):
            cli.main()

        assert sync_mock.call_count == 2

    def test_syncs_single_account(self, tmp_path: Path, monkeypatch) -> None:
        accounts_file = _write_accounts(
            tmp_path, [{"name": "dev", "profile": "default"}, {"name": "prod", "profile": "prod"}]
        )
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", accounts_file)
        monkeypatch.setattr(cfg, "_DATA_DIR", tmp_path)

        sync_mock = MagicMock()
        with (
            patch("finops_dashboard.sync.cli.sync_account", sync_mock),
            patch("finops_dashboard.sync.cli.get_last_sync", return_value=None),
            patch("sys.argv", ["finops-sync", "--account", "dev"]),
        ):
            cli.main()

        assert sync_mock.call_count == 1
        assert sync_mock.call_args[0][0].name == "dev"

    def test_exits_1_on_sync_error(self, tmp_path: Path, monkeypatch) -> None:
        accounts_file = _write_accounts(tmp_path, [{"name": "dev", "profile": "default"}])
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", accounts_file)
        monkeypatch.setattr(cfg, "_DATA_DIR", tmp_path)

        with (
            patch("finops_dashboard.sync.cli.sync_account", side_effect=RuntimeError("boom")),
            patch("finops_dashboard.sync.cli.get_last_sync", return_value=None),
            patch("sys.argv", ["finops-sync"]),
            pytest.raises(SystemExit) as exc_info,
        ):
            cli.main()
        assert exc_info.value.code == 1
