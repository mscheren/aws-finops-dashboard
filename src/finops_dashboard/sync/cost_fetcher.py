"""AWS Cost Explorer data fetching."""

import logging
from datetime import UTC, date, datetime, timedelta

import boto3
from botocore.exceptions import ClientError

from finops_dashboard.config import AccountConfig
from finops_dashboard.sync.db import (
    ensure_schema,
    get_connection,
    upsert_daily_costs,
    upsert_resource_costs,
    write_sync_log,
)

logger = logging.getLogger(__name__)

_CE_REGION = "us-east-1"
_RESOURCE_COST_CHUNK_DAYS = 14


def _ce_client(profile: str):
    """Return a Cost Explorer boto3 client for the given profile."""
    session = boto3.Session(profile_name=profile if profile != "default" else None)
    return session.client("ce", region_name=_CE_REGION)


def _date_range(days: int, since: str | None) -> tuple[str, str]:
    """Return (start_date, end_date) strings for the sync window.

    Cost Explorer end date is exclusive, so end_date = today.
    """
    end = date.today()
    if since:
        try:
            start = datetime.fromisoformat(since).date() - timedelta(days=1)
        except ValueError:
            logger.warning("Could not parse last_sync_at '%s', falling back to %d days", since, days)
            start = end - timedelta(days=days)
    else:
        start = end - timedelta(days=days)
    return start.isoformat(), end.isoformat()


def _parse_daily_costs(results_by_time: list[dict], synced_at: str) -> list[dict]:
    """Flatten Cost Explorer GetCostAndUsage response into row dicts for daily_costs."""
    rows = []
    for period in results_by_time:
        day = period["TimePeriod"]["Start"]
        for group in period.get("Groups", []):
            keys = group["Keys"]
            service = keys[0] if len(keys) > 0 else "Unknown"
            usage_type = keys[1] if len(keys) > 1 else "Unknown"
            metrics = group.get("Metrics", {})
            rows.append(
                {
                    "date": day,
                    "service": service,
                    "usage_type": usage_type,
                    "blended_cost": float(metrics.get("BlendedCost", {}).get("Amount", 0)),
                    "unblended_cost": float(metrics.get("UnblendedCost", {}).get("Amount", 0)),
                    "synced_at": synced_at,
                }
            )
    return rows


def _parse_resource_costs(results_by_time: list[dict], synced_at: str) -> list[dict]:
    """Flatten GetCostAndUsageWithResources response into row dicts for resource_costs."""
    rows = []
    for period in results_by_time:
        day = period["TimePeriod"]["Start"]
        for group in period.get("Groups", []):
            keys = group["Keys"]
            service = keys[0] if len(keys) > 0 else "Unknown"
            resource_id = keys[1] if len(keys) > 1 else "Unknown"
            metrics = group.get("Metrics", {})
            rows.append(
                {
                    "date": day,
                    "service": service,
                    "usage_type": "N/A",
                    "resource_id": resource_id,
                    "blended_cost": float(metrics.get("BlendedCost", {}).get("Amount", 0)),
                    "unblended_cost": float(metrics.get("UnblendedCost", {}).get("Amount", 0)),
                    "synced_at": synced_at,
                }
            )
    return rows


def _fetch_daily_costs(ce_client, start: str, end: str) -> list[dict]:
    """Fetch grouped daily costs from Cost Explorer (paginates automatically)."""
    rows = []
    kwargs = {
        "TimePeriod": {"Start": start, "End": end},
        "Granularity": "DAILY",
        "Metrics": ["BlendedCost", "UnblendedCost"],
        "GroupBy": [
            {"Type": "DIMENSION", "Key": "SERVICE"},
            {"Type": "DIMENSION", "Key": "USAGE_TYPE"},
        ],
    }
    while True:
        response = ce_client.get_cost_and_usage(**kwargs)
        rows.extend(response.get("ResultsByTime", []))
        next_token = response.get("NextPageToken")
        if not next_token:
            break
        kwargs["NextPageToken"] = next_token
    return rows


def _fetch_resource_costs(ce_client, start: str, end: str) -> list[dict] | None:
    """Fetch resource-level costs from Cost Explorer.

    AWS hard-limits GetCostAndUsageWithResources to the last 14 days regardless
    of granularity. The start date is capped accordingly; callers should not
    expect resource data outside that window.

    Returns None if resource-level granularity is unavailable for the account.
    """
    capped_start = max(date.fromisoformat(start), date.today() - timedelta(days=_RESOURCE_COST_CHUNK_DAYS)).isoformat()
    kwargs: dict = {
        "TimePeriod": {"Start": capped_start, "End": end},
        "Granularity": "DAILY",
        "Metrics": ["BlendedCost", "UnblendedCost"],
        "GroupBy": [
            {"Type": "DIMENSION", "Key": "SERVICE"},
            {"Type": "DIMENSION", "Key": "RESOURCE_ID"},
        ],
        "Filter": {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}},
    }
    rows: list[dict] = []
    try:
        while True:
            response = ce_client.get_cost_and_usage_with_resources(**kwargs)
            rows.extend(response.get("ResultsByTime", []))
            next_token = response.get("NextPageToken")
            if not next_token:
                break
            kwargs["NextPageToken"] = next_token
    except ClientError as exc:
        code = exc.response["Error"]["Code"]
        if code in ("DataUnavailableException", "BillingNoDataFoundException"):
            logger.warning("Resource-level cost data not available for this account: %s", code)
            return None
        raise
    return rows


def sync_account(account: AccountConfig, days: int = 90, last_sync: str | None = None) -> None:
    """Sync cost data for a single account into its SQLite database.

    Args:
        account: Account configuration including profile and db_path.
        days: Number of days to backfill when no last_sync timestamp is available.
        last_sync: ISO timestamp of the last successful sync (used to compute start date).
    """
    synced_at = datetime.now(UTC).isoformat()
    start, end = _date_range(days, last_sync)
    logger.info("Syncing account '%s' (profile=%s) from %s to %s", account.name, account.profile, start, end)

    ensure_schema(account.db_path)
    ce = _ce_client(account.profile)

    try:
        raw_daily = _fetch_daily_costs(ce, start, end)
        daily_rows = _parse_daily_costs(raw_daily, synced_at)
        logger.info("Fetched %d daily cost row(s) for '%s'", len(daily_rows), account.name)

        raw_resources = _fetch_resource_costs(ce, start, end)
        resource_rows = _parse_resource_costs(raw_resources, synced_at) if raw_resources is not None else []
        logger.info("Fetched %d resource cost row(s) for '%s'", len(resource_rows), account.name)

        with get_connection(account.db_path) as conn:
            upsert_daily_costs(conn, daily_rows)
            upsert_resource_costs(conn, resource_rows)
            write_sync_log(conn, account.profile, synced_at, "success")

        logger.info("Sync complete for '%s'", account.name)

    except ClientError as exc:
        logger.error("AWS error syncing '%s': %s", account.name, exc)
        with get_connection(account.db_path) as conn:
            write_sync_log(conn, account.profile, synced_at, "error", str(exc))
        raise
