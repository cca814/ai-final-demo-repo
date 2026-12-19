"""SQLite access. Every SQL statement in the project lives in this file."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from .models import LinkAnalytics, LinkStatus

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    code        TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    clicks      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT,
    expires_at  TEXT,
    max_clicks  INTEGER,
    max_clicks_per_minute INTEGER,
    minute_start TEXT,
    minute_clicks INTEGER NOT NULL DEFAULT 0
);
"""


class CodeTakenError(Exception):
    """The short code already exists, including deleted links."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def minute_start(now: datetime) -> str:
    return iso(now.replace(second=0, microsecond=0))


def link_status(row: sqlite3.Row, now: datetime | None = None) -> LinkStatus:
    now = now or utc_now()
    if row["deleted_at"] is not None:
        return "deleted"
    if row["expires_at"] is not None:
        deadline = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
        if now >= deadline:
            return "expired"
    if row["max_clicks"] is not None and row["clicks"] >= row["max_clicks"]:
        return "exhausted"
    if (
        row["max_clicks_per_minute"] is not None
        and row["minute_start"] == minute_start(now)
        and row["minute_clicks"] >= row["max_clicks_per_minute"]
    ):
        return "rate_limited"
    return "active"


@contextmanager
def connect(path: str, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """Open a connection for one request; commit only if no error was raised."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        if immediate:
            # Serialize read/check/write with other redirects and deletions.
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(path: str) -> None:
    with connect(path, immediate=True) as conn:
        conn.execute(SCHEMA)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_clicks (
                code TEXT NOT NULL REFERENCES links(code),
                day TEXT NOT NULL,
                source TEXT NOT NULL,
                device TEXT NOT NULL,
                clicks INTEGER NOT NULL,
                PRIMARY KEY (code, day, source, device)
            )
        """)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(links)")}
        if "max_clicks_per_minute" not in columns:
            conn.execute("ALTER TABLE links ADD COLUMN max_clicks_per_minute INTEGER")
            conn.execute("ALTER TABLE links ADD COLUMN minute_start TEXT")
            conn.execute("ALTER TABLE links ADD COLUMN minute_clicks INTEGER NOT NULL DEFAULT 0")
        if "expires_at" not in columns:
            conn.execute("ALTER TABLE links ADD COLUMN expires_at TEXT")
        if "max_clicks" not in columns:
            conn.execute("ALTER TABLE links ADD COLUMN max_clicks INTEGER")


def get_link(conn: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM links WHERE code = ?",
        (code,),
    ).fetchone()


def insert_link(
    conn: sqlite3.Connection, code: str, url: str,
    ttl_minutes: int | None, max_clicks: int | None, max_clicks_per_minute: int | None,
) -> sqlite3.Row:
    created = utc_now()
    expires = iso(created + timedelta(minutes=ttl_minutes)) if ttl_minutes else None
    try:
        conn.execute(
            "INSERT INTO links (code, url, created_at, expires_at, max_clicks, "
            "max_clicks_per_minute) VALUES (?, ?, ?, ?, ?, ?)",
            (code, url, iso(created), expires, max_clicks, max_clicks_per_minute),
        )
    except sqlite3.IntegrityError as exc:
        raise CodeTakenError(code) from exc
    return get_link(conn, code)


def record_click(
    conn: sqlite3.Connection, code: str, source: str, device: str, now: datetime,
) -> None:
    conn.execute(
        """
        UPDATE links SET clicks = clicks + 1,
            minute_clicks = CASE WHEN minute_start = :minute THEN minute_clicks + 1 ELSE 1 END,
            minute_start = :minute
        WHERE code = :code
        """,
        {"minute": minute_start(now), "code": code},
    )
    conn.execute(
        """
        INSERT INTO daily_clicks (code, day, source, device, clicks)
        VALUES (?, ?, ?, ?, 1)
        ON CONFLICT (code, day, source, device) DO UPDATE SET clicks = clicks + 1
        """,
        (code, now.date().isoformat(), source, device),
    )


def get_analytics(conn: sqlite3.Connection, code: str, days: int) -> LinkAnalytics:
    today = utc_now().date()
    start = today - timedelta(days=days - 1)
    daily = {(start + timedelta(days=i)).isoformat(): 0 for i in range(days)}
    sources = dict.fromkeys(("search", "social", "other", "unknown"), 0)
    devices = dict.fromkeys(("mobile", "desktop", "bot", "unknown"), 0)
    rows = conn.execute(
        "SELECT day, source, device, clicks FROM daily_clicks "
        "WHERE code = ? AND day BETWEEN ? AND ?",
        (code, start.isoformat(), today.isoformat()),
    )
    for row in rows:
        daily[row["day"]] += row["clicks"]
        sources[row["source"]] += row["clicks"]
        devices[row["device"]] += row["clicks"]
    return LinkAnalytics(
        code=code, total=sum(daily.values()), daily=daily, sources=sources, devices=devices,
    )


def soft_delete(conn: sqlite3.Connection, code: str) -> None:
    # The row stays, so its statistics remain and its code is never reused.
    conn.execute(
        "UPDATE links SET deleted_at = ? WHERE code = ? AND deleted_at IS NULL",
        (iso(utc_now()), code),
    )
