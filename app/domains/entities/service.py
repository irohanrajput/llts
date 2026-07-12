"""Entities are discovered from entries, never created by a user.

The same parse() runs on ingest and on the lookup query. That is what guarantees
"order #4521" typed by the owner finds "Order 4521" typed by the warehouse.
"""

import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.parties import propose_parties
from app.core.db.session import SessionLocal
from app.core.logging import get_logger
from app.domains.entities.models import Entity, Mention, UnresolvedMention
from app.domains.entities.parser import EntityMatch, parse
from app.domains.entities.parser.gazetteer import find_known, locate, normalize
from app.domains.entries.models import Entry
from app.domains.lexicon.service import LexiconService

logger = get_logger(__name__)


class EntityService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.lexicon = LexiconService(session)

    async def link_entry(self, entry: Entry) -> None:
        """Parse an entry and persist what it mentions. Runs inside the ingest
        transaction, so mentions are queryable the moment the entry commits."""
        terms = await self.lexicon.terms_for(entry.business_id)
        result = parse(entry.body, terms)

        parties = await self._known_parties(entry.business_id)
        matches = result.matches + find_known(entry.body, parties)

        for match in matches:
            entity_id = await self._upsert_entity(entry.business_id, match)
            await self._add_mention(entry, entity_id, match, "regex")

        for ref in result.unresolved:
            self.session.add(
                UnresolvedMention(
                    business_id=entry.business_id,
                    entry_id=entry.id,
                    span_start=ref.span_start,
                    span_end=ref.span_end,
                    text=ref.text,
                    cluster_key=ref.cluster_key,
                    reason=ref.reason,
                )
            )

        logger.info("entry %s: %d linked, %d unresolved", entry.id, len(matches), len(result.unresolved))

    async def enrich(self, entry: Entry) -> None:
        """Ask the model for party names we don't know yet. Off the write path."""
        parties = await self._known_parties(entry.business_id)
        if find_known(entry.body, parties):
            return  # already linked deterministically — no model call

        for name in await propose_parties(entry.body):
            span = locate(entry.body, name)
            if span is None:
                logger.info("dropped party %r: not present in the entry text", name)
                continue

            match = EntityMatch("party", normalize(name), name, *span)
            entity_id = await self._upsert_entity(entry.business_id, match)
            await self._add_mention(entry, entity_id, match, "llm")
            logger.info("entry %s: party %r linked by llm", entry.id, name)

        await self.session.commit()

    async def _known_parties(self, business_id: uuid.UUID) -> dict[str, str]:
        rows = await self.session.execute(
            select(Entity.canonical_key, Entity.display_name).where(
                Entity.business_id == business_id, Entity.type == "party"
            )
        )
        return dict(rows.all())

    async def _add_mention(
        self, entry: Entry, entity_id: uuid.UUID, match: EntityMatch, extractor: str
    ) -> None:
        await self.session.execute(
            insert(Mention)
            .values(
                business_id=entry.business_id,
                entry_id=entry.id,
                entity_id=entity_id,
                span_start=match.span_start,
                span_end=match.span_end,
                extractor=extractor,
            )
            .on_conflict_do_nothing()
        )

    async def _upsert_entity(self, business_id: uuid.UUID, match: EntityMatch) -> uuid.UUID:
        """ON CONFLICT, never SELECT-then-INSERT: two entries mentioning #4521 at the
        same moment must not race into two rows."""
        stmt = (
            insert(Entity)
            .values(
                business_id=business_id,
                type=match.type,
                canonical_key=match.canonical_key,
                display_name=match.display_name,
            )
            .on_conflict_do_nothing(constraint="uq_entities_identity")
            .returning(Entity.id)
        )
        entity_id = await self.session.scalar(stmt)
        if entity_id is not None:
            return entity_id

        return await self.session.scalar(
            select(Entity.id).where(
                Entity.business_id == business_id,
                Entity.type == match.type,
                Entity.canonical_key == match.canonical_key,
            )
        )

    async def resolve(self, business_id: uuid.UUID, query: str) -> Entity:
        """"Order #4521", "order 4521" and "#4521" all land on the same row.

        The same two passes as ingest, in the same order: identifiers first, then known
        party names. A question naming both ("payment from Sharma for #4521") resolves to
        the order, because an id is the more specific thing to ask about.
        """
        terms = await self.lexicon.terms_for(business_id)
        result = parse(query, terms)
        matches = result.matches

        if not matches:
            matches = find_known(query, await self._known_parties(business_id))

        if not matches:
            # name the word we didn't understand — "floor 2" fails because `floor` is
            # not a cue we know, and that is a lexicon gap, not a bad question
            unknown = next(
                (ref.cluster_key for ref in result.unresolved if ref.reason == "unknown_cue"), None
            )
            raise HTTPException(
                status_code=422,
                detail=(
                    f"I don't know what {unknown!r} refers to"
                    if unknown
                    else "No order, invoice, machine or known party in that question"
                ),
            )

        match = matches[0]
        entity = await self.session.scalar(
            select(Entity).where(
                Entity.business_id == business_id,
                Entity.type == match.type,
                Entity.canonical_key == match.canonical_key,
            )
        )
        if entity is None:
            logger.info("%r -> %s:%s, but nothing mentions it", query, match.type, match.canonical_key)
            raise HTTPException(status_code=404, detail=f"Nothing known about {match.display_name}")

        logger.info("%r -> %s:%s", query, entity.type, entity.canonical_key)
        return entity

    async def timeline(self, business_id: uuid.UUID, entity_id: uuid.UUID) -> list[Entry]:
        """Every entry mentioning this entity, chronologically. One index seek."""
        rows = await self.session.scalars(
            select(Entry)
            .join(Mention, Mention.entry_id == Entry.id)
            .where(Mention.business_id == business_id, Mention.entity_id == entity_id)
            .order_by(Entry.sent_at, Entry.id)
            .distinct()
        )
        entries = list(rows)
        logger.info("timeline: %d entries mention %s", len(entries), entity_id)
        return entries


async def enrich_entry(entry_id: uuid.UUID) -> None:
    """Background task. Needs its own session — the request's is closed by now.

    Nothing here may raise: a failed enrichment is a recall gap, never a lost entry.
    """
    try:
        async with SessionLocal() as session:
            entry = await session.get(Entry, entry_id)
            if entry is not None:
                await EntityService(session).enrich(entry)
    except Exception as exc:
        logger.error("enrichment failed for entry %s: %s", entry_id, exc)
