"""add_workspaces

Revision ID: 0002_workspaces
Revises: da55e2fefdfb
Create Date: 2026-03-09

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0002_workspaces'
down_revision: Union[str, Sequence[str]] = 'da55e2fefdfb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add workspaces table and workspace_id to agents/runs."""
    # Create workspaces table
    op.create_table(
        'workspaces',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('slug', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=False, server_default=''),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='active'),
        sa.Column('root_directory', sa.Text(), nullable=False),
        sa.Column('agents_directory', sa.Text(), nullable=False),
        sa.Column('documents_directory', sa.Text(), nullable=False, server_default=''),
        sa.Column('artifacts_directory', sa.Text(), nullable=False, server_default=''),
        sa.Column('logs_directory', sa.Text(), nullable=False, server_default=''),
        sa.Column('default_provider_id', sa.String(length=36), nullable=True),
        sa.Column('default_permission_profile_id', sa.String(length=36), nullable=True),
        sa.Column('is_default', sa.Boolean(), nullable=False, server_default=sa.text('false')),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text('now()')),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
    )
    op.create_index('ix_workspaces_slug', 'workspaces', ['slug'], unique=True)
    op.create_index('ix_workspaces_is_default', 'workspaces', ['is_default'])

    # Add workspace_id to agents
    op.add_column('agents', sa.Column('workspace_id', sa.String(length=36), nullable=True))
    op.create_index('ix_agents_workspace_id', 'agents', ['workspace_id'])

    # Add workspace_id to runs
    op.add_column('runs', sa.Column('workspace_id', sa.String(length=36), nullable=True))
    op.create_index('ix_runs_workspace_id', 'runs', ['workspace_id'])


def downgrade() -> None:
    """Remove workspaces table and workspace_id from agents/runs."""
    op.drop_index('ix_runs_workspace_id', table_name='runs')
    op.drop_column('runs', 'workspace_id')

    op.drop_index('ix_agents_workspace_id', table_name='agents')
    op.drop_column('agents', 'workspace_id')

    op.drop_index('ix_workspaces_is_default', table_name='workspaces')
    op.drop_index('ix_workspaces_slug', table_name='workspaces')
    op.drop_table('workspaces')
