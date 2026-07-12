import uuid
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator

# how far ahead of the server a client's clock is allowed to be
MAX_CLOCK_SKEW = timedelta(minutes=5)


class EntryCreate(BaseModel):
    body: str = Field(min_length=1, max_length=2000)
    sent_at: datetime | None = None  # defaults to now() server-side

    @field_validator("body")
    @classmethod
    def body_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("body cannot be blank")
        return v

    @field_validator("sent_at")
    @classmethod
    def sent_at_sane(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return v
        if v.tzinfo is None:
            raise ValueError("sent_at must include a timezone")
        # a far-future timestamp would sit at the top of every timeline forever
        if v > datetime.now(timezone.utc) + MAX_CLOCK_SKEW:
            raise ValueError("sent_at is too far in the future")
        return v


class EntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    business_id: uuid.UUID
    author_id: uuid.UUID
    body: str
    sent_at: datetime
    created_at: datetime


class EntryPage(BaseModel):
    items: list[EntryOut]
    total: int
    limit: int
    offset: int
