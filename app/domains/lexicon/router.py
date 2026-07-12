from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.service import current_member
from app.core.db.session import get_session
from app.domains.lexicon.schema import Ignore, Learned, Pending, Teach
from app.domains.lexicon.service import LexiconService
from app.domains.users.models import User

lexicon_router = APIRouter(prefix="/lexicon", tags=["lexicon"])


def get_service(session: AsyncSession = Depends(get_session)) -> LexiconService:
    return LexiconService(session)


@lexicon_router.get("/pending")
async def pending(
    service: LexiconService = Depends(get_service),
    member: User = Depends(current_member),
) -> list[Pending]:
    return [Pending(**row) for row in await service.pending(member.business_id)]


@lexicon_router.post("", status_code=201)
async def teach(
    payload: Teach,
    service: LexiconService = Depends(get_service),
    member: User = Depends(current_member),
) -> Learned:
    return Learned(
        **await service.learn(member.business_id, member.id, payload.term, payload.entity_type)
    )


@lexicon_router.post("/ignore", status_code=201)
async def ignore(
    payload: Ignore,
    service: LexiconService = Depends(get_service),
    member: User = Depends(current_member),
) -> Learned:
    return Learned(**await service.ignore(member.business_id, member.id, payload.term))
