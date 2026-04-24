"""Data access layer — reads from SQLite and returns DataFrames."""

import logging
import sqlite3
from pathlib import Path

import pandas as pd

from finops_dashboard.config import AccountConfig

logger = logging.getLogger(__name__)


def _query(db_path: Path, sql: str, params: tuple = ()) -> pd.DataFrame:
    """Execute a SQL query against a SQLite file and return a DataFrame.

    Returns an empty DataFrame if the file does not exist.
    """
    if not db_path.exists():
        logger.debug("Database %s does not exist yet, returning empty DataFrame", db_path)
        return pd.DataFrame()
    conn = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(sql, conn, params=params)
    finally:
        conn.close()


def get_weekly_totals(accounts: list[AccountConfig], start: str, end: str) -> pd.DataFrame:
    """Return weekly aggregated costs per account.

    Args:
        accounts: Accounts to include.
        start: Inclusive start date (YYYY-MM-DD).
        end: Inclusive end date (YYYY-MM-DD).

    Returns:
        DataFrame with columns: account, week_start, blended_cost, unblended_cost.
    """
    frames = []
    for account in accounts:
        sql = """
            SELECT
                date(date, 'weekday 0', '-6 days') AS week_start,
                SUM(blended_cost)                  AS blended_cost,
                SUM(unblended_cost)                AS unblended_cost
            FROM daily_costs
            WHERE date >= ? AND date <= ?
            GROUP BY week_start
            ORDER BY week_start
        """
        df = _query(account.db_path, sql, (start, end))
        if not df.empty:
            df.insert(0, "account", account.name)
            frames.append(df)
    if not frames:
        return pd.DataFrame(columns=["account", "week_start", "blended_cost", "unblended_cost"])
    return pd.concat(frames, ignore_index=True)


def get_monthly_totals(accounts: list[AccountConfig], start: str, end: str) -> pd.DataFrame:
    """Return monthly aggregated costs per account.

    Args:
        accounts: Accounts to include.
        start: Inclusive start date (YYYY-MM-DD).
        end: Inclusive end date (YYYY-MM-DD).

    Returns:
        DataFrame with columns: account, month, blended_cost, unblended_cost.
    """
    frames = []
    for account in accounts:
        sql = """
            SELECT
                strftime('%Y-%m', date) AS month,
                SUM(blended_cost)       AS blended_cost,
                SUM(unblended_cost)     AS unblended_cost
            FROM daily_costs
            WHERE date >= ? AND date <= ?
            GROUP BY month
            ORDER BY month
        """
        df = _query(account.db_path, sql, (start, end))
        if not df.empty:
            df.insert(0, "account", account.name)
            frames.append(df)
    if not frames:
        return pd.DataFrame(columns=["account", "month", "blended_cost", "unblended_cost"])
    return pd.concat(frames, ignore_index=True)


def get_service_breakdown(account: AccountConfig, start: str, end: str) -> pd.DataFrame:
    """Return cost breakdown by service for one account.

    Args:
        account: Account to query.
        start: Inclusive start date (YYYY-MM-DD).
        end: Inclusive end date (YYYY-MM-DD).

    Returns:
        DataFrame with columns: service, blended_cost, unblended_cost, sorted descending.
    """
    sql = """
        SELECT
            service,
            SUM(blended_cost)   AS blended_cost,
            SUM(unblended_cost) AS unblended_cost
        FROM daily_costs
        WHERE date >= ? AND date <= ?
        GROUP BY service
        ORDER BY blended_cost DESC
    """
    return _query(account.db_path, sql, (start, end))


def get_usage_type_breakdown(account: AccountConfig, start: str, end: str, service: str) -> pd.DataFrame:
    """Return cost breakdown by usage_type for a specific service.

    Args:
        account: Account to query.
        start: Inclusive start date (YYYY-MM-DD).
        end: Inclusive end date (YYYY-MM-DD).
        service: Service name to filter on.

    Returns:
        DataFrame with columns: date, usage_type, blended_cost, unblended_cost.
    """
    sql = """
        SELECT
            date,
            usage_type,
            blended_cost,
            unblended_cost
        FROM daily_costs
        WHERE date >= ? AND date <= ? AND service = ?
        ORDER BY date, blended_cost DESC
    """
    return _query(account.db_path, sql, (start, end, service))


def get_resource_detail(account: AccountConfig, start: str, end: str, service: str) -> pd.DataFrame:
    """Return resource-level cost detail for a service.

    Falls back to an empty DataFrame if resource-level data is unavailable.

    Args:
        account: Account to query.
        start: Inclusive start date (YYYY-MM-DD).
        end: Inclusive end date (YYYY-MM-DD).
        service: Service name to filter on.

    Returns:
        DataFrame with columns: date, resource_id, blended_cost, unblended_cost.
    """
    sql = """
        SELECT
            date,
            resource_id,
            SUM(blended_cost)   AS blended_cost,
            SUM(unblended_cost) AS unblended_cost
        FROM resource_costs
        WHERE date >= ? AND date <= ? AND service = ?
        GROUP BY date, resource_id
        ORDER BY date, blended_cost DESC
    """
    return _query(account.db_path, sql, (start, end, service))


def get_last_sync_times(accounts: list[AccountConfig]) -> dict[str, str | None]:
    """Return the last successful sync timestamp per account name.

    Returns:
        Dict mapping account name to ISO timestamp string, or None if never synced.
    """
    result: dict[str, str | None] = {}
    for account in accounts:
        if not account.db_path.exists():
            result[account.name] = None
            continue
        conn = sqlite3.connect(account.db_path)
        try:
            row = conn.execute(
                "SELECT last_sync_at FROM sync_log WHERE status = 'success' ORDER BY last_sync_at DESC LIMIT 1"
            ).fetchone()
            result[account.name] = row[0] if row else None
        finally:
            conn.close()
    return result
