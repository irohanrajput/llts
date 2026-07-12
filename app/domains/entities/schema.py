import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.domains.entries.schema import EntryOut


class EntityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    canonical_key: str
    display_name: str
    created_at: datetime


class Claim(BaseModel):
    text: str
    cites: list[int]  # 1-based indices into `entries` — the owner can click through


class Summary(BaseModel):
    claims: list[Claim]
    note: str | None  # a caveat that asserts no fact, so it cites nothing
    insufficient_evidence: bool
    dropped: int  # claims the verification gate stripped. Surfaced, never hidden.


class EntityTimeline(BaseModel):
    entity: EntityOut
    entries: list[EntryOut]
    summary: Summary | None = None
