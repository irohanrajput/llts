"""lexicon: allow ignored terms

An "Ignore" tap needs somewhere to live. entity_type='ignored' with polarity='guard'
means "a number next to this word is NOT an entity — a human said so". The parser
already treats every guard identically: claim the number, create nothing, never ask
again. So one row silences a false cluster permanently, with no new code path.

Revision ID: 98bd67af5df0
Revises: 3c2a2b25c123
Create Date: 2026-07-13 04:52:08.037231

"""
from typing import Sequence, Union

from alembic import op

revision: str = '98bd67af5df0'
down_revision: Union[str, None] = '3c2a2b25c123'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

OLD = (
    "(polarity = 'positive' AND entity_type IN ('order','invoice','machine')) "
    "OR (polarity = 'guard' AND entity_type IN ('amount','quantity','duration','datetime'))"
)
NEW = (
    "(polarity = 'positive' AND entity_type IN ('order','invoice','machine')) "
    "OR (polarity = 'guard' AND entity_type IN "
    "('amount','quantity','duration','datetime','ignored'))"
)


def upgrade() -> None:
    op.drop_constraint('ck_lexicon_polarity', 'lexicon', type_='check')
    op.create_check_constraint('ck_lexicon_polarity', 'lexicon', NEW)


def downgrade() -> None:
    op.execute("DELETE FROM lexicon WHERE entity_type = 'ignored'")
    op.drop_constraint('ck_lexicon_polarity', 'lexicon', type_='check')
    op.create_check_constraint('ck_lexicon_polarity', 'lexicon', OLD)
