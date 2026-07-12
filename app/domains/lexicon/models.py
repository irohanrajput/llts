import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TimestampMixin, UUIDMixin

# a tap may only map a word onto a type we already model. Inventing a type is a schema
# change (new display rules, new resolver behaviour), not something a tap gets to do.
TEACHABLE = ("order", "invoice", "machine")


class LexiconTerm(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "lexicon"

    # NULL = global seed shipped by us; a value = learned by that one business
    business_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("businesses.id"), nullable=True
    )
    term: Mapped[str] = mapped_column(String(50), nullable=False)
    term_norm: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    polarity: Mapped[str] = mapped_column(String(10), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="seed")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )

    __table_args__ = (
        # NULLS NOT DISTINCT, or two global seeds could both claim "order"
        UniqueConstraint(
            "business_id",
            "term_norm",
            name="uq_lexicon_term",
            postgresql_nulls_not_distinct=True,
        ),
        # a guard can never carry an entity type, and vice versa
        CheckConstraint(
            "(polarity = 'positive' AND entity_type IN ('order','invoice','machine')) "
            "OR (polarity = 'guard' AND entity_type IN "
            "('amount','quantity','duration','datetime','ignored'))",
            name="ck_lexicon_polarity",
        ),
        CheckConstraint("source IN ('seed','learned','manual')", name="ck_lexicon_source"),
    )
