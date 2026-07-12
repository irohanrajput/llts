import uuid

from fastapi import HTTPException
from sqlalchemy import delete, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.domains.businesses.models import Business
from app.domains.entities.models import Entity, Mention, UnresolvedMention
from app.domains.entries.models import Entry
from app.domains.lexicon.models import LexiconTerm
from app.domains.users.models import User

logger = get_logger(__name__)


class BusinessService:
    def __init__(self, session: AsyncSession):
        self.session = session

    # A failed commit must roll back, or the session stays poisoned. Nothing here should
    # be able to violate a constraint — if it does, the logic above is wrong.
    async def _commit(self) -> None:
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            logger.error("commit failed, rolled back: %s", exc.orig)
            raise HTTPException(
                status_code=409, detail="Operation conflicts with existing data"
            ) from exc

    async def _get_user(self, user_id: uuid.UUID) -> User:
        user = await self.session.get(User, user_id)
        if user is None:
            logger.info("user not found: %s", user_id)
            raise HTTPException(status_code=404, detail="User not found")
        return user

    async def _get_as_member(self, business_id: uuid.UUID, caller_id: uuid.UUID) -> Business:
        caller = await self._get_user(caller_id)

        if caller.business_id != business_id:
            # worth a record: this is someone reaching for another tenant's data
            logger.info(
                "user %s reached for business %s but belongs to %s",
                caller_id,
                business_id,
                caller.business_id,
            )
            raise HTTPException(status_code=404, detail="Business not found")

        business = await self.session.get(Business, business_id)
        if business is None:
            # the caller's business_id points at a business that doesn't exist — that
            # is a broken FK or a bad delete, i.e. our bug
            logger.error("user %s belongs to missing business %s", caller_id, business_id)
            raise HTTPException(status_code=404, detail="Business not found")

        return business

    async def get(self, business_id: uuid.UUID, caller_id: uuid.UUID) -> Business:
        return await self._get_as_member(business_id, caller_id)

    async def create(self, name: str, creator_id: uuid.UUID) -> Business:
        creator = await self._get_user(creator_id)
        if creator.business_id is not None:
            logger.info(
                "user %s already belongs to business %s",
                creator_id,
                creator.business_id,
            )
            raise HTTPException(status_code=409, detail="You already belong to a business")

        business = Business(name=name)
        self.session.add(business)
        await self.session.flush()  # assigns business.id before we reference it

        creator.business_id = business.id
        await self._commit()
        logger.info("business created: %s (%s) by user %s", name, business.id, creator_id)
        return business

    async def update(self, business_id: uuid.UUID, name: str, caller_id: uuid.UUID) -> Business:
        business = await self._get_as_member(business_id, caller_id)
        business.name = name
        await self._commit()
        logger.info("business renamed: %s -> %s", business_id, name)
        return business

    async def delete(
        self, business_id: uuid.UUID, caller_id: uuid.UUID, delete_users: bool = False
    ) -> None:
        business = await self._get_as_member(business_id, caller_id)

        # FK order: mentions point at entries and entities, entities and entries point
        # at the business, and learned lexicon rows point at the business and its users
        await self.session.execute(delete(Mention).where(Mention.business_id == business_id))
        await self.session.execute(
            delete(UnresolvedMention).where(UnresolvedMention.business_id == business_id)
        )
        await self.session.execute(delete(Entity).where(Entity.business_id == business_id))
        await self.session.execute(delete(Entry).where(Entry.business_id == business_id))
        await self.session.execute(
            delete(LexiconTerm).where(LexiconTerm.business_id == business_id)
        )

        if delete_users:
            await self.session.execute(delete(User).where(User.business_id == business_id))
        else:
            await self.session.execute(
                update(User).where(User.business_id == business_id).values(business_id=None)
            )

        await self.session.delete(business)
        await self._commit()
        logger.info(
            "business deleted: %s by user %s (delete_users=%s)",
            business_id,
            caller_id,
            delete_users,
        )

    async def add_user(
        self, business_id: uuid.UUID, user_id: uuid.UUID, caller_id: uuid.UUID
    ) -> User:
        await self._get_as_member(business_id, caller_id)

        user = await self._get_user(user_id)
        if user.business_id == business_id:
            logger.info("user %s is already in business %s", user_id, business_id)
            raise HTTPException(status_code=409, detail="User already in this business")
        if user.business_id is not None:
            logger.info(
                "user %s belongs to business %s, cannot add to %s",
                user_id,
                user.business_id,
                business_id,
            )
            raise HTTPException(status_code=409, detail="User already belongs to another business")

        user.business_id = business_id
        await self._commit()
        logger.info("user %s added to business %s by %s", user_id, business_id, caller_id)
        return user
