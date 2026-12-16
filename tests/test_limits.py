from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from app import db


@pytest.mark.parametrize("field,maximum", [("ttl_minutes", 525600), ("max_clicks", 1000000)])
@pytest.mark.parametrize("value", [0, -1, True, 1.5, "1", "over"])
def test_invalid_limits(client, field, maximum, value):
    body = {"url": "https://example.org", field: maximum + 1 if value == "over" else value}
    response = client.post("/api/links", json=body)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_limits"


def test_defaults_and_upper_bounds(create):
    link = create()
    assert link["status"] == "active"
    assert link["expires_at"] is link["max_clicks"] is None
    limited = create(ttl_minutes=525600, max_clicks=1000000)
    assert limited["max_clicks"] == 1000000
    assert limited["expires_at"] is not None


def test_expiration_and_deletion(client, create, monkeypatch):
    start = datetime(2026, 12, 16, tzinfo=timezone.utc)
    now = start
    monkeypatch.setattr(db, "utc_now", lambda: now)
    link = create(custom_code="event", ttl_minutes=1, max_clicks=2)
    assert link["expires_at"] == "2026-12-16T00:01:00Z"
    now += timedelta(seconds=59)
    assert client.get("/event").status_code == 302
    now += timedelta(seconds=1)
    response = client.get("/event")
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "expired"
    info = client.get("/api/links/event").json()
    assert info["status"] == "expired"
    assert info["clicks"] == 1
    assert info["deleted_at"] is None
    assert client.post("/api/links", json={"url": link["url"], "custom_code": "event"}).status_code == 409
    assert client.delete("/api/links/event").status_code == 204
    assert client.get("/api/links/event").json()["status"] == "deleted"
    assert client.get("/event").json()["error"]["code"] == "gone"


def test_last_click_and_status_priority(client, create, monkeypatch):
    now = datetime(2026, 12, 16, tzinfo=timezone.utc)
    monkeypatch.setattr(db, "utc_now", lambda: now)
    code = create(ttl_minutes=1, max_clicks=1)["code"]
    path = f"/api/links/{code}"
    assert client.get(path).json()["status"] == "active"
    response = client.get(f"/{code}")
    assert response.status_code == 302
    assert response.headers["cache-control"] == "no-store"
    assert client.get(path).json()["status"] == "exhausted"
    response = client.get(f"/{code}")
    assert response.status_code == 410
    assert response.json()["error"]["code"] == "exhausted"
    now += timedelta(minutes=1)
    assert client.get(path).json()["status"] == "expired"
    assert client.get(path).json()["clicks"] == 1


def test_parallel_click_budget(client, create):
    create(custom_code="promo", max_clicks=3)
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses = list(pool.map(client.get, ["/promo"] * 16))
    assert sorted(r.status_code for r in responses) == [302] * 3 + [410] * 13
    assert client.get("/api/links/promo").json()["clicks"] == 3


def test_upgrade_legacy_database(tmp_path):
    path = str(tmp_path / "legacy.db")
    with db.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE links (code TEXT PRIMARY KEY, url TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, deleted_at TEXT);
            INSERT INTO links VALUES ('old', 'https://example.org', 9, '2026-01-01T00:00:00Z', NULL);
        """)
    db.init_db(path)
    db.init_db(path)
    with db.connect(path) as conn:
        row = db.get_link(conn, "old")
        assert row["clicks"] == 9
        assert row["expires_at"] is row["max_clicks"] is None
        assert db.link_status(row) == "active"
