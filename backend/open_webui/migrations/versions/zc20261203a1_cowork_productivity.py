"""Add Zea Cowork tasks, EOD reports and generated artifacts."""

import sqlalchemy as sa
from alembic import op

revision = 'zc20261203a1'
down_revision = '5e7a2c9d4b13'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'cowork_task',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(), nullable=False),
        sa.Column('assignee_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('priority', sa.String(20), nullable=False),
        sa.Column('due_date', sa.String(10), nullable=True),
        sa.Column('completed_at', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_cowork_task_owner', 'cowork_task', ['owner_id'])
    op.create_index('ix_cowork_task_assignee', 'cowork_task', ['assignee_id'])
    op.create_table(
        'cowork_report',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(), nullable=False),
        sa.Column('report_date', sa.String(10), nullable=False),
        sa.Column('completed', sa.Text(), nullable=False),
        sa.Column('in_progress', sa.Text(), nullable=False),
        sa.Column('blockers', sa.Text(), nullable=False),
        sa.Column('tomorrow', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
        sa.Column('updated_at', sa.BigInteger(), nullable=False),
        sa.UniqueConstraint('owner_id', 'report_date', name='uq_cowork_report_owner_date'),
    )
    op.create_table(
        'cowork_artifact',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('owner_id', sa.String(), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('filename', sa.String(250), nullable=False),
        sa.Column('format', sa.String(10), nullable=False),
        sa.Column('mime_type', sa.String(120), nullable=False),
        sa.Column('size', sa.BigInteger(), nullable=False),
        sa.Column('content', sa.LargeBinary(), nullable=False),
        sa.Column('created_at', sa.BigInteger(), nullable=False),
    )
    op.create_index('ix_cowork_artifact_owner_id', 'cowork_artifact', ['owner_id'])


def downgrade():
    op.drop_table('cowork_artifact')
    op.drop_table('cowork_report')
    op.drop_table('cowork_task')
