"""Add Zea Companion preferences, reminders and reminder history."""

import sqlalchemy as sa
from alembic import op

revision = 'zc20261207a1'
down_revision = 'zc20261203a1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'companion_preference',
        sa.Column('user_id', sa.String(), primary_key=True),
        sa.Column('data', sa.JSON(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_table(
        'companion_reminder',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('repeat', sa.String(10), nullable=False),
        sa.Column('timezone', sa.String(64), nullable=False),
        sa.Column('next_at', sa.BigInteger(), nullable=False),
        sa.Column('active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_companion_reminder_user', 'companion_reminder', ['user_id'])
    op.create_table(
        'companion_event',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('event_key', sa.String(200), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('title', sa.String(300), nullable=False),
        sa.Column('detail', sa.Text(), nullable=False),
        sa.Column('source_id', sa.String(), nullable=True),
        sa.Column('status', sa.String(10), nullable=False),
        sa.Column('snoozed_until', sa.BigInteger(), nullable=True),
        sa.Column('starts_at', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.UniqueConstraint('user_id', 'event_key', name='uq_companion_event_occurrence'),
    )
    op.create_index('ix_companion_event_user_updated', 'companion_event', ['user_id', 'updated_at'])


def downgrade():
    op.drop_table('companion_event')
    op.drop_table('companion_reminder')
    op.drop_table('companion_preference')
