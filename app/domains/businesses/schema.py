import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BusinessCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class BusinessUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class BusinessOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    created_at: datetime


class AddUserIn(BaseModel):
    user_id: uuid.UUID
