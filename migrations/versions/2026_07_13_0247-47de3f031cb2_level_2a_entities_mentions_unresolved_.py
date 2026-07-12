"""level 2a: entities, mentions, unresolved_mentions, lexicon

Revision ID: 47de3f031cb2
Revises: a8e92e8b54f9
Create Date: 2026-07-13 02:47:55.468573

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '47de3f031cb2'
down_revision: Union[str, None] = 'a8e92e8b54f9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # must exist BEFORE mentions/unresolved_mentions: their composite FKs reference it
    op.create_unique_constraint('uq_entries_business_id', 'entries', ['business_id', 'id'])

    op.create_table('entities',
    sa.Column('business_id', sa.UUID(), nullable=False),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('canonical_key', sa.String(length=100), nullable=False),
    sa.Column('display_name', sa.String(length=200), nullable=False),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("type IN ('order','invoice','machine','party')", name='ck_entities_type'),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('business_id', 'id', name='uq_entities_business_id'),
    sa.UniqueConstraint('business_id', 'type', 'canonical_key', name='uq_entities_identity')
    )
    op.create_table('lexicon',
    sa.Column('business_id', sa.UUID(), nullable=True),
    sa.Column('term', sa.String(length=50), nullable=False),
    sa.Column('term_norm', sa.String(length=50), nullable=False),
    sa.Column('entity_type', sa.String(length=20), nullable=False),
    sa.Column('polarity', sa.String(length=10), nullable=False),
    sa.Column('source', sa.String(length=10), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(polarity = 'positive' AND entity_type IN ('order','invoice','machine')) OR (polarity = 'guard' AND entity_type IN ('amount','quantity','duration','datetime'))", name='ck_lexicon_polarity'),
    sa.CheckConstraint("source IN ('seed','learned','manual')", name='ck_lexicon_source'),
    sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('business_id', 'term_norm', name='uq_lexicon_term', postgresql_nulls_not_distinct=True)
    )
    op.create_table('mentions',
    sa.Column('business_id', sa.UUID(), nullable=False),
    sa.Column('entry_id', sa.UUID(), nullable=False),
    sa.Column('entity_id', sa.UUID(), nullable=False),
    sa.Column('span_start', sa.Integer(), nullable=False),
    sa.Column('span_end', sa.Integer(), nullable=False),
    sa.Column('extractor', sa.String(length=16), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("extractor IN ('regex','llm','llm_coref','human')", name='ck_mentions_extractor'),
    sa.CheckConstraint('span_end > span_start', name='ck_mentions_span'),
    sa.ForeignKeyConstraint(['business_id', 'entity_id'], ['entities.business_id', 'entities.id'], name='fk_mentions_entity'),
    sa.ForeignKeyConstraint(['business_id', 'entry_id'], ['entries.business_id', 'entries.id'], name='fk_mentions_entry'),
    sa.PrimaryKeyConstraint('entry_id', 'entity_id', 'span_start')
    )
    op.create_index('ix_mentions_lookup', 'mentions', ['business_id', 'entity_id', 'entry_id'], unique=False)
    op.create_table('unresolved_mentions',
    sa.Column('business_id', sa.UUID(), nullable=False),
    sa.Column('entry_id', sa.UUID(), nullable=False),
    sa.Column('span_start', sa.Integer(), nullable=False),
    sa.Column('span_end', sa.Integer(), nullable=False),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('cluster_key', sa.String(length=100), nullable=False),
    sa.Column('reason', sa.String(length=20), nullable=False),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("reason IN ('bare_number','unknown_cue','type_conflict','pronoun')", name='ck_unresolved_reason'),
    sa.ForeignKeyConstraint(['business_id', 'entry_id'], ['entries.business_id', 'entries.id'], name='fk_unresolved_entry'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_unresolved_pending', 'unresolved_mentions', ['business_id', 'cluster_key'], unique=False, postgresql_where=sa.text('resolved_at IS NULL'))


def downgrade() -> None:
    op.drop_index('ix_unresolved_pending', table_name='unresolved_mentions', postgresql_where=sa.text('resolved_at IS NULL'))
    op.drop_table('unresolved_mentions')
    op.drop_index('ix_mentions_lookup', table_name='mentions')
    op.drop_table('mentions')
    op.drop_table('lexicon')
    op.drop_table('entities')

    # last: nothing references it any more
    op.drop_constraint('uq_entries_business_id', 'entries', type_='unique')
