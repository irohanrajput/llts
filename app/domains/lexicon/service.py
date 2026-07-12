import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.entities.parser import Term
from app.domains.lexicon.models import LexiconTerm


class LexiconService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def terms_for(self, business_id: uuid.UUID) -> list[Term]:
        """Global seed plus anything this business has learned. Business rows come
        last so they shadow a seed term of the same name."""
        rows = await self.session.execute(
            select(LexiconTerm.term_norm, LexiconTerm.entity_type, LexiconTerm.polarity)
            .where(
                or_(LexiconTerm.business_id.is_(None), LexiconTerm.business_id == business_id)
            )
            .order_by(LexiconTerm.business_id.nulls_first())
        )
        return [Term(*row) for row in rows]
