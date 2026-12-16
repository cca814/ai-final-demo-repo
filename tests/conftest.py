import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A client backed by a fresh SQLite file in a temporary directory."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("BASE_URL", "http://testserver")
    monkeypatch.delenv("CODE_LENGTH", raising=False)
    with TestClient(app, follow_redirects=False) as c:
        yield c


@pytest.fixture
def create(client):
    """Create a link and return the response JSON."""

    def _create(url="https://www.nycu.edu.tw/", **extra):
        response = client.post("/api/links", json={"url": url, **extra})
        assert response.status_code == 201, response.text
        return response.json()

    return _create
