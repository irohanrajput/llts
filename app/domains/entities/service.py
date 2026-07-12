import uuid

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.cues import is_entity_cue
from app.ai.parties import propose_parties
from app.core.db.session import SessionLocal
from app.core.logging import get_logger
from app.domains.entities.models import Entity, Mention, UnresolvedMention
from app.domains.entities.parser import EntityMatch, parse
from app.domains.entities.parser.gazetteer import find_known, locate, normalize
from app.domains.entries.models import Entry
from app.domains.lexicon.models import LexiconTerm
from app.domains.lexicon.service import LexiconService

logger = get_logger(__name__)


class EntityService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.lexicon = LexiconService(session)

    # Runs inside the ingest transaction — mentions are queryable the moment the entry
    # commits. Re-runnable: mentions upsert, and the backfill calls it again with a grown
    # lexicon (record_unresolved=False, because those rows already exist).
    async def link_entry(self, entry: Entry, record_unresolved: bool = True) -> int:
        terms = await self.lexicon.terms_for(entry.business_id)
        result = parse(entry.body, terms)
        matches = result.matches + find_known(
            entry.body, await self._known_parties(entry.business_id)
        )

        for match in matches:
            entity_id = await self._upsert_entity(entry.business_id, match)
            await self._add_mention(entry, entity_id, match, "regex")

        if record_unresolved:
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
            logger.info(
                "entry %s: %d linked, %d unresolved",
                entry.id,
                len(matches),
                len(result.unresolved),
            )

        return len(matches)

    # The LLM half, off the write path.
    async def enrich(self, entry: Entry) -> None:
        await self._resolve_parties(entry)
        await self._triage_unknown_cues(entry)
        await self.session.commit()

    async def _resolve_parties(self, entry: Entry) -> None:
        parties = await self._known_parties(entry.business_id)
        if find_known(entry.body, parties):
            return  # already known — a dictionary hit, no model call

        for name in await propose_parties(entry.body):
            span = locate(entry.body, name)
            if span is None:
                logger.info("dropped party %r: not present in the entry text", name)
                continue

            match = EntityMatch("party", normalize(name), name, *span)
            entity_id = await self._upsert_entity(entry.business_id, match)
            await self._add_mention(entry, entity_id, match, "llm")
            logger.info("entry %s: party %r linked by llm", entry.id, name)

    # The parser flags any unknown word sitting where a cue would sit — "shipment 3" but
    # also "send 4". Without this, the tap queue fills with verbs and the owner ignores it.
    async def _triage_unknown_cues(self, entry: Entry) -> None:
        rows = await self.session.execute(
            select(UnresolvedMention.cluster_key, UnresolvedMention.text).where(
                UnresolvedMention.business_id == entry.business_id,
                UnresolvedMention.entry_id == entry.id,
                UnresolvedMention.reason == "unknown_cue",
                UnresolvedMention.resolved_at.is_(None),
            )
        )

        for cluster_key, sample in rows.all():
            if await is_entity_cue(cluster_key, [sample]) is not False:
                continue  # a real cue, or the model is unsure — the human decides

            # created_by stays NULL: provenance says a model closed this, not a person
            await self.session.execute(
                insert(LexiconTerm)
                .values(
                    business_id=entry.business_id,
                    term=cluster_key,
                    term_norm=cluster_key,
                    entity_type="ignored",
                    polarity="guard",
                    source="learned",
                )
                .on_conflict_do_nothing(constraint="uq_lexicon_term")
            )
            await self.session.execute(
                update(UnresolvedMention)
                .where(
                    UnresolvedMention.business_id == entry.business_id,
                    UnresolvedMention.cluster_key == cluster_key,
                    UnresolvedMention.resolved_at.is_(None),
                )
                .values(resolved_at=func.now())
            )
            logger.info("triage: %r is not a cue — never asking again", cluster_key)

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

    # ON CONFLICT, never SELECT-then-INSERT: two entries naming #4521 at the same moment
    # must not race into two rows.
    async def _upsert_entity(self, business_id: uuid.UUID, match: EntityMatch) -> uuid.UUID:
        entity_id = await self.session.scalar(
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
        if entity_id is not None:
            return entity_id

        return await self.session.scalar(
            select(Entity.id).where(
                Entity.business_id == business_id,
                Entity.type == match.type,
                Entity.canonical_key == match.canonical_key,
            )
        )

    # The same two passes as ingest, in the same order: identifiers first, then known
    # party names. That is why "Order #4521" finds the message typed as "#4521 stuck".
    async def resolve(self, business_id: uuid.UUID, query: str) -> Entity:
        terms = await self.lexicon.terms_for(business_id)
        result = parse(query, terms)
        matches = result.matches or find_known(query, await self._known_parties(business_id))

        if not matches:
            unknown = next(
                (r.cluster_key for r in result.unresolved if r.reason == "unknown_cue"),
                None,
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
            raise HTTPException(status_code=404, detail=f"Nothing known about {match.display_name}")

        logger.info("%r -> %s:%s", query, entity.type, entity.canonical_key)
        return entity

    async def timeline(self, business_id: uuid.UUID, entity_id: uuid.UUID) -> list[Entry]:
        rows = await self.session.scalars(
            select(Entry)
            .join(Mention, Mention.entry_id == Entry.id)
            .where(Mention.business_id == business_id, Mention.entity_id == entity_id)
            .order_by(Entry.sent_at, Entry.id)
            .distinct()
        )
        return list(rows)


# Background task: its own session (the request's is closed), and it must never raise.
# A failed enrichment is a recall gap, never a lost entry.
async def enrich_entry(entry_id: uuid.UUID) -> None:
    try:
        async with SessionLocal() as session:
            entry = await session.get(Entry, entry_id)
            if entry is not None:
                await EntityService(session).enrich(entry)
    except Exception as exc:
        logger.error("enrichment failed for entry %s: %s", entry_id, exc)
