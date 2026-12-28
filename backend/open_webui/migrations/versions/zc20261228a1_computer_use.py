"""Add Zea Computer Use task and action history."""

import sqlalchemy as sa
from alembic import op

revision = 'zc20261228a1'
down_revision = 'zc20261207a1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'computer_use_task',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(), nullable=False),
        sa.Column('goal', sa.Text(), nullable=False),
        sa.Column('mode', sa.String(20), nullable=False),
        sa.Column('model_id', sa.String(200), nullable=False),
        sa.Column('status', sa.String(30), nullable=False),
        sa.Column('summary', sa.Text(), nullable=False),
        sa.Column('confirm_every', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.Column('finished_at', sa.BigInteger(), nullable=True),
    )
    op.create_index('ix_computer_use_task_owner', 'computer_use_task', ['owner_id'])
    op.create_table(
        'computer_use_action',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('task_id', sa.String(36), nullable=False),
        sa.Column('owner_id', sa.String(), nullable=False),
        sa.Column('seq', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('risk', sa.Text(), nullable=True),
        sa.Column('detail', sa.Text(), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_computer_use_action_task', 'computer_use_action', ['task_id'])


def downgrade():
    op.drop_table('computer_use_action')
    op.drop_table('computer_use_task')
