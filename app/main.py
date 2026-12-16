"""FastAPI application: routes, input validation and error handling."""

import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import codes, db
from .config import get_settings
from .models import CreateLinkRequest, LinkResponse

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


app = FastAPI(title="URL Shortener", version="1.0.0", lifespan=lifespan)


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
    return LinkResponse(
        code=row["code"],
        short_url=f"{get_settings().base_url}/{row['code']}",
        url=row["url"],
        clicks=row["clicks"],
        created_at=row["created_at"],
        deleted_at=row["deleted_at"],
    )


def insert_with_generated_code(conn: sqlite3.Connection, url: str, length: int) -> sqlite3.Row:
    for _ in range(MAX_GENERATE_ATTEMPTS):
        try:
            return db.insert_link(conn, codes.generate_code(length), url)
        except db.CodeTakenError:
            continue
    raise APIError(500, "code_generation_failed", "Could not generate a unique short code.")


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
        if body.custom_code is None:
            row = insert_with_generated_code(conn, body.url, settings.code_length)
        else:
            try:
                row = db.insert_link(conn, body.custom_code, body.url)
            except db.CodeTakenError:
                raise APIError(
                    409, "code_taken", f"Short code '{body.custom_code}' is already in use."
                ) from None
    return to_response(row)


@app.get("/api/links/{code}", response_model=LinkResponse)
def get_link(code: str) -> LinkResponse:
    with db.connect(get_settings().database_path) as conn:
        row = db.get_link(conn, code)
    if row is None:
        raise not_found(code)
    return to_response(row)


@app.delete("/api/links/{code}", status_code=204)
def delete_link(code: str) -> Response:
    with db.connect(get_settings().database_path) as conn:
        row = db.get_link(conn, code)
        if row is None:
            raise not_found(code)
        if row["deleted_at"] is not None:
            raise gone(code)
        db.soft_delete(conn, code)
    return Response(status_code=204)


# Declared last so it never shadows the routes above.
@app.get("/{code}")
def redirect(code: str) -> RedirectResponse:
    with db.connect(get_settings().database_path) as conn:
        row = db.get_link(conn, code)
        if row is None:
            raise not_found(code)
        if row["deleted_at"] is not None:
            raise gone(code)
        db.increment_clicks(conn, code)
    # 302, not 301: browsers cache a 301 and skip the server, so clicks would go uncounted.
    return RedirectResponse(row["url"], status_code=302)
