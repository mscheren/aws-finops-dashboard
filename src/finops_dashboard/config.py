"""Runtime configuration loaded from the user-local accounts.yaml file."""

import logging
from dataclasses import dataclass, field
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

_ACCOUNTS_FILE = Path(__file__).parent.parent.parent / "accounts.yaml"
_EXAMPLE_FILE = Path(__file__).parent.parent.parent / "accounts.example.yaml"
_DATA_DIR = Path(__file__).parent.parent.parent / "data"


@dataclass
class AccountConfig:
    """Configuration for a single AWS account."""

    name: str
    profile: str
    db_path: Path = field(init=False)

    def __post_init__(self) -> None:
        self.db_path = _DATA_DIR / f"{self.name}.db"


def load_accounts() -> list[AccountConfig]:
    """Load account configurations from accounts.yaml.

    Raises:
        FileNotFoundError: If accounts.yaml does not exist.
        ValueError: If accounts.yaml is missing required fields.
    """
    if not _ACCOUNTS_FILE.exists():
        raise FileNotFoundError(
            f"accounts.yaml not found at {_ACCOUNTS_FILE}. "
            f"Copy {_EXAMPLE_FILE} to {_ACCOUNTS_FILE} and fill in your AWS profile names."
        )

    with _ACCOUNTS_FILE.open() as fh:
        raw = yaml.safe_load(fh)

    if not isinstance(raw, dict) or "accounts" not in raw:
        raise ValueError("accounts.yaml must contain a top-level 'accounts' list.")

    accounts = []
    for entry in raw["accounts"]:
        if "name" not in entry or "profile" not in entry:
            raise ValueError("Each account entry must have 'name' and 'profile' fields.")
        accounts.append(AccountConfig(name=entry["name"], profile=entry["profile"]))

    logger.debug("Loaded %d account(s) from %s", len(accounts), _ACCOUNTS_FILE)
    return accounts


def get_data_dir() -> Path:
    """Return the data directory, creating it if necessary."""
    _DATA_DIR.mkdir(exist_ok=True)
    return _DATA_DIR
