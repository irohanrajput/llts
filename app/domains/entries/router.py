import uuid
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.service import current_member
from app.core.db.session import get_session
from app.domains.entities.service import enrich_entry
from app.domains.entries.schema import EntryCreate, EntryOut, EntryPage
from app.domains.entries.service import EntryService
from app.domains.users.models import User

entry_router = APIRouter(prefix="/entries", tags=["entries"])


def get_service(session: AsyncSession = Depends(get_session)) -> EntryService:
    return EntryService(session)


@entry_router.post("", status_code=201)
async def create_entry(
    payload: EntryCreate,
    background: BackgroundTasks,
    service: EntryService = Depends(get_service),
    member: User = Depends(current_member),
) -> EntryOut:
    entry = await service.create(member.business_id, member.id, payload.body, payload.sent_at)
    background.add_task(enrich_entry, entry.id)  # the LLM never blocks the write
    return entry


@entry_router.get("")
async def list_entries(
    author_id: uuid.UUID | None = None,
    sent_from: datetime | None = Query(None, alias="from"),
    sent_to: datetime | None = Query(None, alias="to"),
    q: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    service: EntryService = Depends(get_service),
    member: User = Depends(current_member),
) -> EntryPage:
    items, total = await service.list(
        member.business_id, author_id, sent_from, sent_to, q, limit, offset
    )
    return EntryPage(items=items, total=total, limit=limit, offset=offset)


@entry_router.get("/{entry_id}")
async def get_entry(
    entry_id: uuid.UUID,
    service: EntryService = Depends(get_service),
    member: User = Depends(current_member),
) -> EntryOut:
    return await service.get(member.business_id, entry_id)
