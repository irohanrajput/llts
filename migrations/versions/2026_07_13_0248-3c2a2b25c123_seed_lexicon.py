"""seed lexicon

The global cue vocabulary (business_id IS NULL). Reference data: the parser cannot
work without it, so it ships with the schema rather than in a separate seed script.

Each row says "a number adjacent to `term` is an `entity_type`".
polarity=guard means the number is claimed and is NOT an entity — that is what stops
"paid ₹2,550", "20 pcs" and "down for 2 hours" from producing orders.

Revision ID: 3c2a2b25c123
Revises: 47de3f031cb2
Create Date: 2026-07-13 02:48:27.047433

"""
import uuid
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = '3c2a2b25c123'
down_revision: Union[str, None] = '47de3f031cb2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (term, entity_type, polarity)
SEED = [
    # orders — Indian B2B uses PO/SO, and a bare "#4521" is an order by convention
    ("order", "order", "positive"),
    ("orders", "order", "positive"),
    ("ord", "order", "positive"),
    ("ordr", "order", "positive"),
    ("po", "order", "positive"),
    ("so", "order", "positive"),
    ("#", "order", "positive"),

    # invoices, bills, delivery challans
    ("invoice", "invoice", "positive"),
    ("inv", "invoice", "positive"),
    ("bill", "invoice", "positive"),
    ("challan", "invoice", "positive"),
    ("chalan", "invoice", "positive"),

    # the shop floor
    ("line", "machine", "positive"),
    ("press", "machine", "positive"),
    ("machine", "machine", "positive"),
    ("mc", "machine", "positive"),
    ("cnc", "machine", "positive"),

    # GUARD: money — stops "paid ₹2,550" becoming order 2550
    ("rs", "amount", "guard"),
    ("rs.", "amount", "guard"),
    ("inr", "amount", "guard"),
    ("₹", "amount", "guard"),
    ("rupees", "amount", "guard"),
    ("lakh", "amount", "guard"),
    ("lakhs", "amount", "guard"),
    ("crore", "amount", "guard"),
    ("/-", "amount", "guard"),

    # GUARD: counts — stops "20 pcs dispatched" becoming order 20
    ("kg", "quantity", "guard"),
    ("kgs", "quantity", "guard"),
    ("pcs", "quantity", "guard"),
    ("pieces", "quantity", "guard"),
    ("nos", "quantity", "guard"),
    ("units", "quantity", "guard"),
    ("box", "quantity", "guard"),
    ("boxes", "quantity", "guard"),
    ("bags", "quantity", "guard"),
    ("ton", "quantity", "guard"),
    ("tons", "quantity", "guard"),
    ("mt", "quantity", "guard"),
    ("qty", "quantity", "guard"),

    # GUARD: time — stops "line 2 down for 2 hours" producing a second machine
    ("hour", "duration", "guard"),
    ("hours", "duration", "guard"),
    ("hr", "duration", "guard"),
    ("hrs", "duration", "guard"),
    ("day", "duration", "guard"),
    ("days", "duration", "guard"),
    ("week", "duration", "guard"),
    ("weeks", "duration", "guard"),
    ("min", "duration", "guard"),
    ("mins", "duration", "guard"),
    ("minutes", "duration", "guard"),
    ("month", "duration", "guard"),
    ("months", "duration", "guard"),

    # GUARD: clock
    ("am", "datetime", "guard"),
    ("pm", "datetime", "guard"),
]


def upgrade() -> None:
    lexicon = sa.table(
        "lexicon",
        sa.column("id", sa.UUID),
        sa.column("business_id", sa.UUID),
        sa.column("term", sa.String),
        sa.column("term_norm", sa.String),
        sa.column("entity_type", sa.String),
        sa.column("polarity", sa.String),
        sa.column("source", sa.String),
    )
    op.bulk_insert(
        lexicon,
        [
            {
                "id": uuid.uuid4(),
                "business_id": None,  # global seed
                "term": term,
                "term_norm": term.lower(),
                "entity_type": entity_type,
                "polarity": polarity,
                "source": "seed",
            }
            for term, entity_type, polarity in SEED
        ],
    )


def downgrade() -> None:
    op.execute("DELETE FROM lexicon WHERE source = 'seed' AND business_id IS NULL")
