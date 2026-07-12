from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.answer import summarize
from app.core.auth.service import current_member
from app.core.db.session import get_session
from app.domains.entities.schema import EntityTimeline
from app.domains.entities.service import EntityService
from app.domains.users.models import User

entity_router = APIRouter(prefix="/entities", tags=["entities"])


def get_service(session: AsyncSession = Depends(get_session)) -> EntityService:
    return EntityService(session)


@entity_router.get("")
async def lookup_entity(
    q: str = Query(description='"order #4521" · "Order 4521" · "#4521" · "line 2" · "Sharma"'),
    summary: bool = False,
    question: str | None = None,
    service: EntityService = Depends(get_service),
    member: User = Depends(current_member),
) -> EntityTimeline:
    entity = await service.resolve(member.business_id, q)
    entries = await service.timeline(member.business_id, entity.id)

    if not summary:
        return EntityTimeline(entity=entity, entries=entries)

    result = await summarize(
        question or f"What is the current status of {entity.display_name}?",
        [entry.body for entry in entries],
    )
    return EntityTimeline(entity=entity, entries=entries, summary=result)
