"""Settings read from environment variables, with defaults for local use."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    base_url: str
    database_path: str
    code_length: int


def get_settings() -> Settings:
    return Settings(
        base_url=os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/"),
        database_path=os.environ.get("DATABASE_PATH", "shortener.db"),
        code_length=int(os.environ.get("CODE_LENGTH", "7")),
    )
