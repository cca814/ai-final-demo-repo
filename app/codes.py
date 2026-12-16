"""Short code generation and custom code validation."""

import re
import secrets

# Base58: digits and letters without the look-alikes 0, O, I and l,
# so a code read aloud or copied from paper is not mistyped.
ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

# Paths the app already serves; a short code with one of these names
# would never be reached.
RESERVED = frozenset({"api", "docs", "redoc", "openapi.json", "static"})

_CUSTOM_CODE = re.compile(r"[A-Za-z0-9_-]{3,32}")


def is_reserved(code: str) -> bool:
    return code.lower() in RESERVED


def generate_code(length: int) -> str:
    while True:
        code = "".join(secrets.choice(ALPHABET) for _ in range(length))
        if not is_reserved(code):
            return code


def is_valid_custom_code(code: str) -> bool:
    return _CUSTOM_CODE.fullmatch(code) is not None and not is_reserved(code)
