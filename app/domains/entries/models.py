"""A short update filed by a team member. Immutable once written."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base, TimestampMixin, UUIDMixin


class Entry(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "entries"

    # target for the composite FKs on mentions / unresolved_mentions, which is what
    # makes a cross-business link impossible rather than merely forbidden
    __table_args__ = (UniqueConstraint("business_id", "id", name="uq_entries_business_id"),)

    business_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("businesses.id"),
        nullable=False,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)

    # what the client says the entry is from; untrusted, may be backdated or out of order
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
