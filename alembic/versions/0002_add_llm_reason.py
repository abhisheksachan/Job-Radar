"""add llm_reason to jobs

Revision ID: 0002
Revises: 0001
Create Date: 2026-05-15
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("llm_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "llm_reason")
