"""SQLite storage layer for temperature logs and runtime settings."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator

DEFAULT_DB_NAME = "system_logs.db"


@contextmanager
def get_connection(db_path: str = DEFAULT_DB_NAME) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection with WAL mode and Row factory."""
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_database(db_path: str = DEFAULT_DB_NAME) -> None:
    """Create required tables and indexes if they do not already exist."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS temp_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                temperature REAL NOT NULL,
                status TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_temp_logs_status
            ON temp_logs(status)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )


def log_temperature(
    timestamp: str,
    temperature: float,
    status: str,
    db_path: str = DEFAULT_DB_NAME,
) -> int:
    """Insert a single temperature reading and return the new row ID."""
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO temp_logs (timestamp, temperature, status)
            VALUES (?, ?, ?)
            """,
            (timestamp, round(float(temperature), 2), status),
        )
        return int(cursor.lastrowid)


def get_latest_reading(db_path: str = DEFAULT_DB_NAME) -> dict[str, Any] | None:
    """Return the most recent reading, or None if the table is empty."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, timestamp, temperature, status
            FROM temp_logs
            ORDER BY id DESC
            LIMIT 1
            """
        ).fetchone()
    return dict(row) if row else None


def get_stats(
    db_path: str = DEFAULT_DB_NAME,
    window: int | None = None,
) -> dict[str, Any]:
    """Compute aggregate statistics over all rows or the most recent `window` rows."""
    with get_connection(db_path) as conn:
        if window is not None and window > 0:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN status = 'ALERT' THEN 1 ELSE 0 END) AS alert_count,
                    AVG(temperature) AS avg_temp,
                    MIN(temperature) AS min_temp,
                    MAX(temperature) AS max_temp
                FROM (
                    SELECT temperature, status
                    FROM temp_logs
                    ORDER BY id DESC
                    LIMIT ?
                )
                """,
                (window,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_count,
                    SUM(CASE WHEN status = 'ALERT' THEN 1 ELSE 0 END) AS alert_count,
                    AVG(temperature) AS avg_temp,
                    MIN(temperature) AS min_temp,
                    MAX(temperature) AS max_temp
                FROM temp_logs
                """
            ).fetchone()

    total = int(row["total_count"] or 0)
    alerts = int(row["alert_count"] or 0)
    return {
        "total_count": total,
        "alert_count": alerts,
        "normal_count": total - alerts,
        "alert_rate": round((alerts / total) * 100.0, 1) if total > 0 else 0.0,
        "avg_temp": round(float(row["avg_temp"]), 2) if row["avg_temp"] is not None else None,
        "min_temp": round(float(row["min_temp"]), 2) if row["min_temp"] is not None else None,
        "max_temp": round(float(row["max_temp"]), 2) if row["max_temp"] is not None else None,
    }


def get_logs(
    db_path: str = DEFAULT_DB_NAME,
    limit: int = 50,
    offset: int = 0,
    status: str = "ALL",
) -> tuple[list[dict[str, Any]], int]:
    """Fetch paginated logs (newest first) along with the matching total count."""
    status_filter = status.upper()
    with get_connection(db_path) as conn:
        if status_filter in ("NORMAL", "ALERT"):
            total_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM temp_logs WHERE status = ?",
                (status_filter,),
            ).fetchone()
            rows = conn.execute(
                """
                SELECT id, timestamp, temperature, status
                FROM temp_logs
                WHERE status = ?
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (status_filter, limit, offset),
            ).fetchall()
        else:
            total_row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM temp_logs"
            ).fetchone()
            rows = conn.execute(
                """
                SELECT id, timestamp, temperature, status
                FROM temp_logs
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()

    return [dict(r) for r in rows], int(total_row["cnt"] or 0)


def get_chart_series(
    db_path: str = DEFAULT_DB_NAME,
    limit: int = 60,
) -> list[dict[str, Any]]:
    """Fetch the most recent `limit` readings in chronological order."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, timestamp, temperature, status
            FROM temp_logs
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def get_all_logs_for_export(db_path: str = DEFAULT_DB_NAME) -> list[dict[str, Any]]:
    """Return all logs ordered chronologically for CSV export."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, timestamp, temperature, status
            FROM temp_logs
            ORDER BY id ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def clear_logs(db_path: str = DEFAULT_DB_NAME) -> int:
    """Delete all temperature logs and return the number of rows removed."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM temp_logs")
        conn.execute("DELETE FROM sqlite_sequence WHERE name = 'temp_logs'")
        return int(cursor.rowcount)


def save_setting(key: str, value: str, db_path: str = DEFAULT_DB_NAME) -> None:
    """Persist a key/value setting in SQLite."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO settings (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, str(value)),
        )


def load_settings(db_path: str = DEFAULT_DB_NAME) -> dict[str, str]:
    """Load all persisted settings from SQLite."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    return {str(r["key"]): str(r["value"]) for r in rows}
