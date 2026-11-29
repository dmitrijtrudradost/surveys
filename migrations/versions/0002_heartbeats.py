"""worker heartbeat

Revision ID: 0002_heartbeats
Revises: 0001_initial
Create Date: 2026-11-25

"""

import sqlalchemy as sa

from alembic import op

revision = "0002_heartbeats"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "service_heartbeats",
        sa.Column("name", sa.String(64), primary_key=True),
        sa.Column("beat_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("service_heartbeats")
