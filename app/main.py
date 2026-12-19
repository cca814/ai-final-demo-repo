"""FastAPI application: routes, input validation and error handling."""

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import codes, db
from .config import get_settings
from .models import CreateLinkRequest, LinkAnalytics, LinkResponse

STATIC_DIR = Path(__file__).parent / "static"
MAX_URL_LENGTH = 2048
MAX_GENERATE_ATTEMPTS = 5


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db(get_settings().database_path)
    yield


app = FastAPI(title="URL Shortener", version="1.2.0", lifespan=lifespan)


# ---------- Errors ----------

def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"code": code, "message": message}},
    )


@app.exception_handler(APIError)
async def handle_api_error(request: Request, exc: APIError) -> JSONResponse:
    return error_response(exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    for error in exc.errors():
        field = error["loc"][-1] if error["loc"] else None
        if field == "days":
            return error_response(400, "invalid_days", "Days must be an integer from 1 to 30.")
        if field in ("ttl_minutes", "max_clicks", "max_clicks_per_minute"):
            return error_response(400, "invalid_limits", f"Invalid {field}: {error['msg']}")
    return error_response(
        400,
        "invalid_request",
        "The request body must be JSON with a string field 'url'.",
    )


@app.exception_handler(StarletteHTTPException)
async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
    return error_response(exc.status_code, code, str(exc.detail))


def not_found(code: str) -> APIError:
    return APIError(404, "not_found", f"Short code '{code}' does not exist.")


def gone(code: str) -> APIError:
    return APIError(410, "gone", f"Short code '{code}' has been deleted.")


# ---------- Helpers ----------

def validate_url(url: str) -> None:
    error = APIError(
        400,
        "invalid_url",
        f"URL must start with http:// or https:// and be at most {MAX_URL_LENGTH} characters.",
    )
    if len(url) > MAX_URL_LENGTH or any(c.isspace() or ord(c) < 32 for c in url):
        raise error
    try:
        parsed = urlparse(url)
    except ValueError:
        raise error from None
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise error


def to_response(row: sqlite3.Row) -> LinkResponse:
    now = db.utc_now()
    status = db.link_status(row, now)
    return LinkResponse(
        code=row["code"],
        short_url=f"{get_settings().base_url}/{row['code']}",
        url=row["url"],
        clicks=row["clicks"],
        created_at=row["created_at"],
        deleted_at=row["deleted_at"],
        expires_at=row["expires_at"],
        max_clicks=row["max_clicks"],
        max_clicks_per_minute=row["max_clicks_per_minute"],
        retry_after_seconds=60 - now.second if status == "rate_limited" else None,
        status=status,
    )


def traffic_source(referrer: str) -> str:
    try:
        parsed = urlparse(referrer)
        host = parsed.hostname
    except ValueError:
        return "unknown"
    if parsed.scheme not in ("http", "https") or not host:
        return "unknown"
    host = "." + host.rstrip(".")
    if host.endswith((".google.com", ".google.com.tw", ".bing.com", ".duckduckgo.com")):
        return "search"
    if host.endswith((".facebook.com", ".instagram.com", ".x.com", ".t.co", ".linkedin.com")):
        return "social"
    return "other"


def device_type(user_agent: str) -> str:
    agent = user_agent.lower()
    if any(token in agent for token in ("bot", "crawler", "spider", "preview")):
        return "bot"
    if any(token in agent for token in ("mobile", "android", "iphone", "ipad")):
        return "mobile"
    if any(token in agent for token in ("windows", "macintosh", "x11", "linux")):
        return "desktop"
    return "unknown"


# ---------- Routes ----------

@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/api/links", status_code=201, response_model=LinkResponse)
def create_link(body: CreateLinkRequest) -> LinkResponse:
    validate_url(body.url)
    if body.custom_code is not None and not codes.is_valid_custom_code(body.custom_code):
        raise APIError(
            400,
            "invalid_code",
            "Custom code must be 3-32 characters of A-Z, a-z, 0-9, '-' or '_', "
            "and must not be a reserved word.",
        )

    settings = get_settings()
    with db.connect(settings.database_path) as conn:
        for _ in range(MAX_GENERATE_ATTEMPTS):
            code = body.custom_code or codes.generate_code(settings.code_length)
            try:
                row = db.insert_link(
                    conn, code, body.url, body.ttl_minutes, body.max_clicks,
                    body.max_clicks_per_minute,
                )
                break
            except db.CodeTakenError:
                if body.custom_code is not None:
                    raise APIError(
                        409, "code_taken", f"Short code '{code}' is already in use."
                    ) from None
        else:
            raise APIError(500, "code_generation_failed", "Could not generate a unique short code.")
    return to_response(row)


@app.get("/api/links/{code}", response_model=LinkResponse)
def get_link(code: str) -> LinkResponse:
    with db.connect(get_settings().database_path) as conn:
        row = db.get_link(conn, code)
    if row is None:
        raise not_found(code)
    return to_response(row)


@app.get("/api/links/{code}/analytics")
def analytics(code: str, days: int = Query(7, ge=1, le=30)) -> LinkAnalytics:
    with db.connect(get_settings().database_path) as conn:
        if db.get_link(conn, code) is None:
            raise not_found(code)
        return db.get_analytics(conn, code, days)


@app.delete("/api/links/{code}", status_code=204)
def delete_link(code: str) -> Response:
    with db.connect(get_settings().database_path, immediate=True) as conn:
        row = db.get_link(conn, code)
        if row is None:
            raise not_found(code)
        if row["deleted_at"] is not None:
            raise gone(code)
        db.soft_delete(conn, code)
    return Response(status_code=204)


# Declared last so it never shadows the routes above.
@app.get("/{code}", responses={429: {"description": "Per-minute redirect limit reached"}})
def redirect(code: str, request: Request) -> Response:
    with db.connect(get_settings().database_path, immediate=True) as conn:
        row = db.get_link(conn, code)
        if row is None:
            raise not_found(code)
        now = db.utc_now()
        status = db.link_status(row, now)
        if status == "deleted":
            raise gone(code)
        if status == "expired":
            raise APIError(410, "expired", "This link has expired.")
        if status == "exhausted":
            raise APIError(410, "exhausted", "This link has reached its click limit.")
        if status == "rate_limited":
            response = error_response(429, "rate_limited", "This link has reached its minute limit.")
            response.headers["Retry-After"] = str(60 - now.second)
            response.headers["Cache-Control"] = "no-store"
            return response
        source = traffic_source(request.headers.get("referer", ""))
        device = device_type(request.headers.get("user-agent", ""))
        db.record_click(conn, code, source, device, now)
    return RedirectResponse(row["url"], status_code=302, headers={"Cache-Control": "no-store"})
