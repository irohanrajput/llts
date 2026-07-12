from typing import Literal

from pydantic import BaseModel, Field

from app.domains.lexicon.models import TEACHABLE


class Pending(BaseModel):
    cluster_key: str
    reason: str
    count: int
    sample: str


class Teach(BaseModel):
    term: str = Field(min_length=1, max_length=50)
    entity_type: Literal[TEACHABLE]  # type: ignore[valid-type]


class Ignore(BaseModel):
    term: str = Field(min_length=1, max_length=50)


class Learned(BaseModel):
    term: str
    entity_type: str
    linked: int  # mentions created across ALL of history by this one tap
    resolved: int  # questions this tap closed
