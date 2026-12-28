"""Add per-task metrics (latency, model calls, tokens) to Computer Use tasks."""

import sqlalchemy as sa
from alembic import op

revision = 'zc20261229a1'
down_revision = 'zc20261228a1'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('computer_use_task', sa.Column('metrics', sa.Text(), nullable=False, server_default='{}'))


def downgrade():
    op.drop_column('computer_use_task', 'metrics')
