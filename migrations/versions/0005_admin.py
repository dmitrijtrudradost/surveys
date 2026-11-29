"""administrator flag

Revision ID: 0005_admin
Revises: 0004_allow_custom
Create Date: 2026-11-29

"""

import sqlalchemy as sa

from alembic import op

revision = "0005_admin"
down_revision = "0004_allow_custom"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("users", "is_admin")
