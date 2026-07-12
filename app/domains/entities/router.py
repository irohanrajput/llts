from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.answer import summarize
from app.core.auth.service import current_member
from app.core.db.session import get_session
from app.domains.entities.schema import Claim, EntityTimeline, Summary
from app.domains.entities.service import EntityService
from app.domains.users.models import User

entity_router = APIRouter(prefix="/entities", tags=["entities"])


def get_service(session: AsyncSession = Depends(get_session)) -> EntityService:
    return EntityService(session)


@entity_router.get("")
async def lookup_entity(
    q: str = Query(description='"order #4521" · "Order 4521" · "#4521" · "line 2"'),
    summary: bool = False,
    question: str | None = None,
    service: EntityService = Depends(get_service),
    member: User = Depends(current_member),
) -> EntityTimeline:
    """Everything known about an entity, chronologically. The query runs through the
    same parser as ingest, so the spellings cannot disagree.

    summary=true asks the model to answer from those entries and nothing else. Every
    claim it returns is verified against them before you see it.
    """
    entity = await service.resolve(member.business_id, q)
    entries = await service.timeline(member.business_id, entity.id)

    if not summary:
        return EntityTimeline(entity=entity, entries=entries)

    result = await summarize(
        question or f"What is the current status of {entity.display_name}?",
        [entry.body for entry in entries],
    )
    return EntityTimeline(
        entity=entity,
        entries=entries,
        summary=Summary(
            claims=[Claim(text=c.text, cites=c.cites) for c in result.claims],
            note=result.note,
            insufficient_evidence=result.insufficient_evidence,
            dropped=result.dropped,
        ),
    )
