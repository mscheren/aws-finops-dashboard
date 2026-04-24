"""SQLite schema creation and upsert helpers for cost data."""

import logging
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)

_DDL = """
CREATE TABLE IF NOT EXISTS daily_costs (
    date           TEXT NOT NULL,
    service        TEXT NOT NULL,
    usage_type     TEXT NOT NULL,
    blended_cost   REAL NOT NULL DEFAULT 0.0,
    unblended_cost REAL NOT NULL DEFAULT 0.0,
    synced_at      TEXT NOT NULL,
    PRIMARY KEY (date, service, usage_type)
);

CREATE TABLE IF NOT EXISTS resource_costs (
    date           TEXT NOT NULL,
    service        TEXT NOT NULL,
    usage_type     TEXT NOT NULL,
    resource_id    TEXT NOT NULL,
    blended_cost   REAL NOT NULL DEFAULT 0.0,
    unblended_cost REAL NOT NULL DEFAULT 0.0,
    synced_at      TEXT NOT NULL,
    PRIMARY KEY (date, service, usage_type, resource_id)
);

CREATE TABLE IF NOT EXISTS sync_log (
    profile      TEXT NOT NULL,
    last_sync_at TEXT NOT NULL,
    status       TEXT NOT NULL,
    message      TEXT
);

CREATE INDEX IF NOT EXISTS idx_daily_costs_date ON daily_costs (date);
CREATE INDEX IF NOT EXISTS idx_resource_costs_date ON resource_costs (date);
"""


@contextmanager
def get_connection(db_path: Path) -> Generator[sqlite3.Connection, None, None]:
    """Yield an open SQLite connection, committing on success and rolling back on error."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_schema(db_path: Path) -> None:
    """Create all tables and indexes if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.executescript(_DDL)
    logger.debug("Schema ensured for %s", db_path)


def upsert_daily_costs(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Insert or replace daily cost rows.

    Args:
        conn: Open SQLite connection (caller manages transaction).
        rows: List of dicts with keys matching daily_costs columns.

    Returns:
        Number of rows affected.
    """
    if not rows:
        return 0
    sql = """
        INSERT INTO daily_costs (date, service, usage_type, blended_cost, unblended_cost, synced_at)
        VALUES (:date, :service, :usage_type, :blended_cost, :unblended_cost, :synced_at)
        ON CONFLICT(date, service, usage_type) DO UPDATE SET
            blended_cost   = excluded.blended_cost,
            unblended_cost = excluded.unblended_cost,
            synced_at      = excluded.synced_at
    """
    conn.executemany(sql, rows)
    logger.debug("Upserted %d daily_cost row(s)", len(rows))
    return len(rows)


def upsert_resource_costs(conn: sqlite3.Connection, rows: list[dict]) -> int:
    """Insert or replace resource-level cost rows.

    Args:
        conn: Open SQLite connection (caller manages transaction).
        rows: List of dicts with keys matching resource_costs columns.

    Returns:
        Number of rows affected.
    """
    if not rows:
        return 0
    sql = """
        INSERT INTO resource_costs
            (date, service, usage_type, resource_id, blended_cost, unblended_cost, synced_at)
        VALUES
            (:date, :service, :usage_type, :resource_id, :blended_cost, :unblended_cost, :synced_at)
        ON CONFLICT(date, service, usage_type, resource_id) DO UPDATE SET
            blended_cost   = excluded.blended_cost,
            unblended_cost = excluded.unblended_cost,
            synced_at      = excluded.synced_at
    """
    conn.executemany(sql, rows)
    logger.debug("Upserted %d resource_cost row(s)", len(rows))
    return len(rows)


def write_sync_log(conn: sqlite3.Connection, profile: str, synced_at: str, status: str, message: str = "") -> None:
    """Append a sync log entry."""
    conn.execute(
        "INSERT INTO sync_log (profile, last_sync_at, status, message) VALUES (?, ?, ?, ?)",
        (profile, synced_at, status, message),
    )


def get_last_sync(db_path: Path, profile: str) -> str | None:
    """Return the ISO timestamp of the last successful sync, or None."""
    if not db_path.exists():
        return None
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT last_sync_at FROM sync_log WHERE profile = ? AND status = 'success' ORDER BY last_sync_at DESC LIMIT 1",
            (profile,),
        ).fetchone()
    return row["last_sync_at"] if row else None
