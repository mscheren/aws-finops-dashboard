"""Unit tests for finops_dashboard.config."""

from pathlib import Path

import pytest
import yaml

from finops_dashboard import config as cfg


def _write_accounts(tmp_path: Path, content: dict) -> Path:
    path = tmp_path / "accounts.yaml"
    path.write_text(yaml.dump(content))
    return path


class TestLoadAccounts:
    def test_loads_valid_config(self, tmp_path: Path, monkeypatch) -> None:
        accounts_file = _write_accounts(
            tmp_path, {"accounts": [{"name": "dev", "profile": "default"}, {"name": "prod", "profile": "prod-profile"}]}
        )
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", accounts_file)
        accounts = cfg.load_accounts()
        assert len(accounts) == 2
        assert accounts[0].name == "dev"
        assert accounts[0].profile == "default"
        assert accounts[1].name == "prod"

    def test_raises_if_file_missing(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", tmp_path / "missing.yaml")
        monkeypatch.setattr(cfg, "_EXAMPLE_FILE", tmp_path / "accounts.example.yaml")
        with pytest.raises(FileNotFoundError, match="accounts.yaml not found"):
            cfg.load_accounts()

    def test_raises_if_no_accounts_key(self, tmp_path: Path, monkeypatch) -> None:
        path = tmp_path / "accounts.yaml"
        path.write_text("something: else\n")
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", path)
        with pytest.raises(ValueError, match="top-level 'accounts' list"):
            cfg.load_accounts()

    def test_raises_if_entry_missing_name(self, tmp_path: Path, monkeypatch) -> None:
        accounts_file = _write_accounts(tmp_path, {"accounts": [{"profile": "default"}]})
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", accounts_file)
        with pytest.raises(ValueError, match="'name' and 'profile'"):
            cfg.load_accounts()

    def test_raises_if_entry_missing_profile(self, tmp_path: Path, monkeypatch) -> None:
        accounts_file = _write_accounts(tmp_path, {"accounts": [{"name": "dev"}]})
        monkeypatch.setattr(cfg, "_ACCOUNTS_FILE", accounts_file)
        with pytest.raises(ValueError, match="'name' and 'profile'"):
            cfg.load_accounts()


class TestAccountConfig:
    def test_db_path_uses_name(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(cfg, "_DATA_DIR", tmp_path)
        account = cfg.AccountConfig(name="my-account", profile="default")
        account.db_path = cfg._DATA_DIR / f"{account.name}.db"
        assert account.db_path == tmp_path / "my-account.db"


class TestGetDataDir:
    def test_creates_dir(self, tmp_path: Path, monkeypatch) -> None:
        data_dir = tmp_path / "data"
        monkeypatch.setattr(cfg, "_DATA_DIR", data_dir)
        result = cfg.get_data_dir()
        assert result.exists()
        assert result == data_dir
