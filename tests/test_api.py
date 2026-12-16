import pytest

from app.codes import ALPHABET

URL = "https://www.nycu.edu.tw/"


def error_code(response):
    return response.json()["error"]["code"]


# ---------- POST /api/links ----------

def test_a1_create_with_generated_code(client):
    response = client.post("/api/links", json={"url": URL})
    assert response.status_code == 201
    data = response.json()
    assert len(data["code"]) == 7
    assert set(data["code"]) <= set(ALPHABET)
    assert data["short_url"] == f"http://testserver/{data['code']}"
    assert data["url"] == URL
    assert data["clicks"] == 0
    assert data["created_at"].endswith("Z")
    assert data["deleted_at"] is None


def test_a2_create_with_custom_code(create):
    assert create(custom_code="nycu")["code"] == "nycu"


def test_a3_same_url_twice_gives_two_codes(create):
    assert create()["code"] != create()["code"]


@pytest.mark.parametrize(
    "url",
    ["ftp://example.com/file", "javascript:alert(1)", "not a url", "https://", "http://a.com/\r\nX: y"],
)
def test_a4_rejects_non_http_urls(client, url):
    response = client.post("/api/links", json={"url": url})
    assert response.status_code == 400
    assert error_code(response) == "invalid_url"


def test_a5_rejects_urls_over_2048_characters(client):
    url = "https://example.com/" + "a" * 2029
    assert len(url) == 2049
    response = client.post("/api/links", json={"url": url})
    assert response.status_code == 400
    assert error_code(response) == "invalid_url"


def test_a5_accepts_url_of_exactly_2048_characters(client):
    url = "https://example.com/" + "a" * 2028
    assert client.post("/api/links", json={"url": url}).status_code == 201


@pytest.mark.parametrize("custom_code", ["ab", "a b", "api"])
def test_a6_rejects_invalid_custom_code(client, custom_code):
    response = client.post("/api/links", json={"url": URL, "custom_code": custom_code})
    assert response.status_code == 400
    assert error_code(response) == "invalid_code"


def test_a7_rejects_taken_custom_code(client, create):
    create(custom_code="nycu")
    response = client.post("/api/links", json={"url": URL, "custom_code": "nycu"})
    assert response.status_code == 409
    assert error_code(response) == "code_taken"


def test_a8_rejects_missing_url(client):
    response = client.post("/api/links", json={})
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


def test_a8_rejects_malformed_json(client):
    response = client.post(
        "/api/links", content="{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 400
    assert error_code(response) == "invalid_request"


# ---------- GET /{code} ----------

def test_r1_redirects_with_302(client, create):
    code = create()["code"]
    response = client.get(f"/{code}")
    assert response.status_code == 302
    assert response.headers["location"] == URL


def test_r2_counts_every_click(client, create):
    code = create()["code"]
    for _ in range(3):
        client.get(f"/{code}")
    assert client.get(f"/api/links/{code}").json()["clicks"] == 3


def test_r3_unknown_code_is_404(client):
    response = client.get("/nope123")
    assert response.status_code == 404
    assert error_code(response) == "not_found"


# ---------- GET /api/links/{code} ----------

def test_s1_returns_link_details(client, create):
    created = create(custom_code="nycu")
    response = client.get("/api/links/nycu")
    assert response.status_code == 200
    assert response.json() == created


def test_s2_lookup_does_not_count_as_click(client, create):
    create(custom_code="nycu")
    client.get("/api/links/nycu")
    assert client.get("/api/links/nycu").json()["clicks"] == 0


def test_s3_unknown_code_is_404(client):
    response = client.get("/api/links/nope123")
    assert response.status_code == 404
    assert error_code(response) == "not_found"


# ---------- DELETE /api/links/{code} ----------

def test_d1_delete_returns_204(client, create):
    create(custom_code="nycu")
    response = client.delete("/api/links/nycu")
    assert response.status_code == 204
    assert response.content == b""


def test_d2_deleted_link_redirect_is_410(client, create):
    create(custom_code="nycu")
    client.delete("/api/links/nycu")
    response = client.get("/nycu")
    assert response.status_code == 410
    assert error_code(response) == "gone"


def test_d3_deleted_link_keeps_its_stats(client, create):
    create(custom_code="nycu")
    client.get("/nycu")
    client.get("/nycu")
    client.delete("/api/links/nycu")
    response = client.get("/api/links/nycu")
    assert response.status_code == 200
    data = response.json()
    assert data["clicks"] == 2
    assert data["deleted_at"] is not None


def test_d4_deleted_code_cannot_be_reused(client, create):
    create(custom_code="nycu")
    client.delete("/api/links/nycu")
    response = client.post("/api/links", json={"url": URL, "custom_code": "nycu"})
    assert response.status_code == 409
    assert error_code(response) == "code_taken"


def test_d5_delete_unknown_code_is_404(client):
    response = client.delete("/api/links/nope123")
    assert response.status_code == 404
    assert error_code(response) == "not_found"


def test_d6_delete_twice_is_410(client, create):
    create(custom_code="nycu")
    client.delete("/api/links/nycu")
    response = client.delete("/api/links/nycu")
    assert response.status_code == 410
    assert error_code(response) == "gone"
