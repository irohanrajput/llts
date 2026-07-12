"""Entries: append-only updates filed by a user, always scoped to their business.

An entry is never updated or deleted — a correction is a new entry. That is what
makes it possible to reason about conflicting reports over time.
"""

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.domains.entries.models import Entry
from app.domains.users.models import User

logger = get_logger(__name__)


class EntryService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _get_member(self, user_id: uuid.UUID) -> User:
        """Resolve the token's user id into a user with a business.

        This is the tenant lookup, not an optimisation: the token carries only a user
        id, and every query here is scoped by business_id. The users row is the only
        thing that connects the two.
        """
        user = await self.session.get(User, user_id)
        if user is None:
            # a signed token for a user that no longer exists: they were deleted while
            # the token was still valid
            logger.info("token names a user that no longer exists: %s", user_id)
            raise HTTPException(status_code=401, detail="User no longer exists")

        if user.business_id is None:
            logger.info("user %s has no business", user_id)
            raise HTTPException(status_code=403, detail="You must belong to a business")

        return user

    async def create(self, author_id: uuid.UUID, body: str, sent_at: datetime | None) -> Entry:
        author = await self._get_member(author_id)

        entry = Entry(
            business_id=author.business_id,
            author_id=author.id,
            body=body,
            sent_at=sent_at or datetime.now(timezone.utc),
        )
        self.session.add(entry)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            # the author and their business were both just verified, so a constraint
            # failure here means the write path is wrong
            logger.error("entry insert failed, rolled back: %s", exc.orig)
            raise HTTPException(status_code=409, detail="Could not save entry") from exc

        logger.info(
            "entry %s filed by user %s in business %s", entry.id, author.id, author.business_id
        )
        return entry

    async def get(self, entry_id: uuid.UUID, caller_id: uuid.UUID) -> Entry:
        caller = await self._get_member(caller_id)

        entry = await self.session.get(Entry, entry_id)
        # an entry in another business is a 404, not a 403 — we don't confirm it exists
        if entry is None or entry.business_id != caller.business_id:
            logger.info("entry %s not visible to user %s", entry_id, caller_id)
            raise HTTPException(status_code=404, detail="Entry not found")

        return entry

    async def list(
        self,
        caller_id: uuid.UUID,
        author_id: uuid.UUID | None = None,
        sent_from: datetime | None = None,
        sent_to: datetime | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Entry], int]:
        caller = await self._get_member(caller_id)

        if sent_from and sent_to and sent_from > sent_to:
            logger.info("bad date range from=%s to=%s", sent_from, sent_to)
            raise HTTPException(status_code=422, detail="'from' must be before 'to'")

        # the tenant filter is not optional and never client-supplied
        filters = [Entry.business_id == caller.business_id]

        if author_id:
            filters.append(Entry.author_id == author_id)
        if sent_from:
            filters.append(Entry.sent_at >= sent_from)
        if sent_to:
            filters.append(Entry.sent_at < sent_to)  # half-open, so day ranges don't overlap
        if q:
            filters.append(Entry.body.ilike(f"%{q}%"))

        total = await self.session.scalar(select(func.count()).select_from(Entry).where(*filters))
        rows = await self.session.scalars(
            select(Entry)
            .where(*filters)
            .order_by(Entry.sent_at.desc(), Entry.id.desc())  # id breaks ties, paging stays stable
            .limit(limit)
            .offset(offset)
        )
        return list(rows), total or 0
