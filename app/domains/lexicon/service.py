import uuid

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.domains.entities.models import UnresolvedMention
from app.domains.entities.parser import Term
from app.domains.entries.models import Entry
from app.domains.lexicon.models import TEACHABLE, LexiconTerm

logger = get_logger(__name__)


class LexiconService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def terms_for(self, business_id: uuid.UUID) -> list[Term]:
        rows = await self.session.execute(
            select(LexiconTerm.term_norm, LexiconTerm.entity_type, LexiconTerm.polarity)
            .where(
                or_(
                    LexiconTerm.business_id.is_(None),
                    LexiconTerm.business_id == business_id,
                )
            )
            .order_by(LexiconTerm.business_id.nulls_first())
        )
        return [Term(*row) for row in rows]

    async def pending(self, business_id: uuid.UUID) -> list[dict]:
        rows = await self.session.execute(
            select(
                UnresolvedMention.cluster_key,
                UnresolvedMention.reason,
                func.count().label("count"),
                func.min(UnresolvedMention.text).label("sample"),
            )
            .where(
                UnresolvedMention.business_id == business_id,
                UnresolvedMention.resolved_at.is_(None),
            )
            .group_by(UnresolvedMention.cluster_key, UnresolvedMention.reason)
            .order_by(func.count().desc())
        )
        return [dict(row._mapping) for row in rows]

    async def learn(
        self, business_id: uuid.UUID, user_id: uuid.UUID, term: str, entity_type: str
    ) -> dict:
        if entity_type not in TEACHABLE:
            raise HTTPException(
                status_code=422,
                detail=f"A tap can only map a word onto {', '.join(TEACHABLE)}",
            )
        return await self._teach(business_id, user_id, term, entity_type, "positive")

    async def ignore(self, business_id: uuid.UUID, user_id: uuid.UUID, term: str) -> dict:
        return await self._teach(business_id, user_id, term, "ignored", "guard")

    async def _teach(
        self,
        business_id: uuid.UUID,
        user_id: uuid.UUID,
        term: str,
        entity_type: str,
        polarity: str,
    ) -> dict:
        term_norm = term.strip().lower()
        if not term_norm:
            raise HTTPException(status_code=422, detail="term cannot be blank")

        await self.session.execute(
            insert(LexiconTerm)
            .values(
                business_id=business_id,
                term=term.strip(),
                term_norm=term_norm,
                entity_type=entity_type,
                polarity=polarity,
                source="learned",
                created_by=user_id,
            )
            .on_conflict_do_nothing(constraint="uq_lexicon_term")
        )

        linked = await self._backfill(business_id)

        resolved = await self.session.execute(
            update(UnresolvedMention)
            .where(
                UnresolvedMention.business_id == business_id,
                UnresolvedMention.cluster_key == term_norm,
                UnresolvedMention.resolved_at.is_(None),
            )
            .values(resolved_at=func.now())
        )
        await self.session.commit()

        logger.info(
            "learned %r -> %s (%s): %d mentions across history, %d questions closed",
            term_norm,
            entity_type,
            polarity,
            linked,
            resolved.rowcount,
        )
        return {
            "term": term_norm,
            "entity_type": entity_type,
            "linked": linked,
            "resolved": resolved.rowcount,
        }

    async def _backfill(self, business_id: uuid.UUID) -> int:
        from app.domains.entities.service import EntityService  # cyclic at import time

        entities = EntityService(self.session)
        entries = await self.session.scalars(select(Entry).where(Entry.business_id == business_id))

        linked = 0
        for entry in entries:
            linked += await entities.link_entry(entry, record_unresolved=False)
        return linked
