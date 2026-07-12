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


class EntityTimeline(BaseModel):
    entity: EntityOut
    entries: list[EntryOut]
