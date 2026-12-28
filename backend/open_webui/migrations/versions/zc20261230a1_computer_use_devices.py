"""Add Computer Use devices: a paired desktop agent can reconnect by itself with a revocable token."""

import sqlalchemy as sa
from alembic import op

revision = 'zc20261230a1'
down_revision = 'zc20261229a1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'computer_use_device',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(), nullable=False),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('last_seen', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_computer_use_device_owner', 'computer_use_device', ['owner_id'])
    op.create_index('uq_computer_use_device_token', 'computer_use_device', ['token_hash'], unique=True)


def downgrade():
    op.drop_table('computer_use_device')
