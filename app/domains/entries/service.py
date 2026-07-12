"""Entries: append-only updates, always scoped to a business.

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
from app.domains.entities.service import EntityService
from app.domains.entries.models import Entry

logger = get_logger(__name__)


class EntryService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.entities = EntityService(session)

    async def create(
        self, business_id: uuid.UUID, author_id: uuid.UUID, body: str, sent_at: datetime | None
    ) -> Entry:
        entry = Entry(
            business_id=business_id,
            author_id=author_id,
            body=body,
            sent_at=sent_at or datetime.now(timezone.utc),
        )
        self.session.add(entry)

        try:
            await self.session.flush()  # entry.id, which the mentions reference
            await self.entities.link_entry(entry)  # regex only: microseconds, same txn
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            logger.error("entry insert failed, rolled back: %s", exc.orig)
            raise HTTPException(status_code=409, detail="Could not save entry") from exc

        logger.info("entry %s filed by %s in business %s", entry.id, author_id, business_id)
        return entry

    async def get(self, business_id: uuid.UUID, entry_id: uuid.UUID) -> Entry:
        entry = await self.session.get(Entry, entry_id)
        # an entry in another business is a 404, not a 403 — we don't confirm it exists
        if entry is None or entry.business_id != business_id:
            logger.info("entry %s not visible to business %s", entry_id, business_id)
            raise HTTPException(status_code=404, detail="Entry not found")
        return entry

    async def list(
        self,
        business_id: uuid.UUID,
        author_id: uuid.UUID | None = None,
        sent_from: datetime | None = None,
        sent_to: datetime | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Entry], int]:
        if sent_from and sent_to and sent_from > sent_to:
            raise HTTPException(status_code=422, detail="'from' must be before 'to'")

        # the tenant filter is not optional and never client-supplied
        filters = [Entry.business_id == business_id]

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
