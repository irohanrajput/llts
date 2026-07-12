"""Entities are discovered from messages, never created by a user.

entities  — a thing that was mentioned. Identity is (business, type, canonical_key).
mentions  — the index: which entry mentions which entity, at which character span.
unresolved_mentions — "something is here and we don't know what". The tap queue.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TimestampMixin, UUIDMixin

ENTITY_TYPES = ("order", "invoice", "machine", "party")
EXTRACTORS = ("regex", "llm", "llm_coref", "human")
UNRESOLVED_REASONS = ("bare_number", "unknown_cue", "type_conflict", "pronoun")


class Entity(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "entities"

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)

    # the normalizer's output — "4521", "line:2", "sharma". THIS is the identity.
    canonical_key: Mapped[str] = mapped_column(String(100), nullable=False)

    # for a party, the key is normalized and the original casing is unrecoverable
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)

    __table_args__ = (
        # 4521 != 4522 (key), order != invoice (type), Acme != Bolt (business)
        UniqueConstraint("business_id", "type", "canonical_key", name="uq_entities_identity"),
        UniqueConstraint("business_id", "id", name="uq_entities_business_id"),
        CheckConstraint(
            "type IN ('order','invoice','machine','party')", name="ck_entities_type"
        ),
    )


class Mention(Base):
    __tablename__ = "mentions"

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)

    # offsets into entries.body — the evidence anchor, and the LLM validation gate
    span_start: Mapped[int] = mapped_column(Integer, primary_key=True)
    span_end: Mapped[int] = mapped_column(Integer, nullable=False)

    # was this proven, or guessed?
    extractor: Mapped[str] = mapped_column(String(16), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        # composite FKs: a mention physically cannot link one business's entry to
        # another business's entity — the FK has nothing to point at
        ForeignKeyConstraint(
            ["business_id", "entry_id"],
            ["entries.business_id", "entries.id"],
            name="fk_mentions_entry",
        ),
        ForeignKeyConstraint(
            ["business_id", "entity_id"],
            ["entities.business_id", "entities.id"],
            name="fk_mentions_entity",
        ),
        # the lookup index. This is what makes entity search O(matches), not O(all rows).
        Index("ix_mentions_lookup", "business_id", "entity_id", "entry_id"),
        CheckConstraint("span_end > span_start", name="ck_mentions_span"),
        CheckConstraint(
            "extractor IN ('regex','llm','llm_coref','human')", name="ck_mentions_extractor"
        ),
    )


class UnresolvedMention(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "unresolved_mentions"

    business_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)

    span_start: Mapped[int] = mapped_column(Integer, nullable=False)
    span_end: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    # groups identical mysteries so one tap can resolve all of them at once:
    # the unknown cue ("kaam") when there is one, else the bare number ("4521")
    cluster_key: Mapped[str] = mapped_column(String(100), nullable=False)

    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "entry_id"],
            ["entries.business_id", "entries.id"],
            name="fk_unresolved_entry",
        ),
        # the tap queue: only rows still awaiting a human
        Index(
            "ix_unresolved_pending",
            "business_id",
            "cluster_key",
            postgresql_where=(resolved_at.is_(None)),
        ),
        CheckConstraint(
            "reason IN ('bare_number','unknown_cue','type_conflict','pronoun')",
            name="ck_unresolved_reason",
        ),
    )
