"""CLI entry point for syncing AWS cost data."""

import argparse
import logging
import sys

from finops_dashboard.config import load_accounts
from finops_dashboard.sync.cost_fetcher import sync_account
from finops_dashboard.sync.db import get_last_sync

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sync AWS Cost Explorer data into local SQLite databases.",
    )
    parser.add_argument(
        "--account",
        default="all",
        help="Account name to sync (as defined in accounts.yaml), or 'all' (default).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=90,
        help="Number of days to backfill when no prior sync exists (default: 90).",
    )
    return parser


def main() -> None:
    """Entry point for the finops-sync CLI command."""
    args = _build_parser().parse_args()

    try:
        all_accounts = load_accounts()
    except (FileNotFoundError, ValueError) as exc:
        logger.error("%s", exc)
        sys.exit(1)

    if args.account == "all":
        targets = all_accounts
    else:
        targets = [a for a in all_accounts if a.name == args.account]
        if not targets:
            available = ", ".join(a.name for a in all_accounts)
            logger.error("Account '%s' not found in accounts.yaml. Available: %s", args.account, available)
            sys.exit(1)

    errors = []
    for account in targets:
        last_sync = get_last_sync(account.db_path, account.profile)
        try:
            sync_account(account, days=args.days, last_sync=last_sync)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed to sync account '%s': %s", account.name, exc)
            errors.append(account.name)

    if errors:
        logger.error("Sync failed for %d account(s): %s", len(errors), ", ".join(errors))
        sys.exit(1)


if __name__ == "__main__":
    main()
