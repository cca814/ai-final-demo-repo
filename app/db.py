"""SQLite access. Every SQL statement in the project lives in this file."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    code        TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    clicks      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    deleted_at  TEXT
);
"""


class CodeTakenError(Exception):
    """The short code already exists, including deleted links."""


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@contextmanager
def connect(path: str) -> Iterator[sqlite3.Connection]:
    """Open a connection for one request; commit only if no error was raised."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(path: str) -> None:
    with connect(path) as conn:
        conn.executescript(SCHEMA)


def get_link(conn: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT code, url, clicks, created_at, deleted_at FROM links WHERE code = ?",
        (code,),
    ).fetchone()


def insert_link(conn: sqlite3.Connection, code: str, url: str) -> sqlite3.Row:
    try:
        conn.execute(
            "INSERT INTO links (code, url, created_at) VALUES (?, ?, ?)",
            (code, url, now_iso()),
        )
    except sqlite3.IntegrityError as exc:
        raise CodeTakenError(code) from exc
    return get_link(conn, code)


def increment_clicks(conn: sqlite3.Connection, code: str) -> None:
    # A single UPDATE, so concurrent clicks cannot overwrite each other.
    conn.execute("UPDATE links SET clicks = clicks + 1 WHERE code = ?", (code,))


def soft_delete(conn: sqlite3.Connection, code: str) -> None:
    # The row stays, so its statistics remain and its code is never reused.
    conn.execute(
        "UPDATE links SET deleted_at = ? WHERE code = ? AND deleted_at IS NULL",
        (now_iso(), code),
    )
