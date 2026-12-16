"""Request and response models."""

from pydantic import BaseModel


class CreateLinkRequest(BaseModel):
    url: str
    custom_code: str | None = None


class LinkResponse(BaseModel):
    code: str
    short_url: str
    url: str
    clicks: int
    created_at: str
    deleted_at: str | None
