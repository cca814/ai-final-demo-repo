"""Request and response models."""

from typing import Literal

from pydantic import BaseModel, Field

LinkStatus = Literal["active", "expired", "exhausted", "rate_limited", "deleted"]


class CreateLinkRequest(BaseModel):
    url: str
    custom_code: str | None = None
    ttl_minutes: int | None = Field(default=None, strict=True, ge=1, le=525600)
    max_clicks: int | None = Field(default=None, strict=True, ge=1, le=1000000)
    max_clicks_per_minute: int | None = Field(default=None, strict=True, ge=1, le=1000000)


class LinkResponse(BaseModel):
    code: str
    short_url: str
    url: str
    clicks: int
    created_at: str
    deleted_at: str | None
    expires_at: str | None
    max_clicks: int | None
    max_clicks_per_minute: int | None
    retry_after_seconds: int | None
    status: LinkStatus


class LinkAnalytics(BaseModel):
    code: str
    total: int
    daily: dict[str, int]
    sources: dict[str, int]
    devices: dict[str, int]
