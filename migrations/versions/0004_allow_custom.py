"""question allow custom answer

Revision ID: 0004_allow_custom
Revises: 0003_custom_answers
Create Date: 2026-11-26

"""

import sqlalchemy as sa

from alembic import op

revision = "0004_allow_custom"
down_revision = "0003_custom_answers"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "questions",
        sa.Column("allow_custom", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade():
    op.drop_column("questions", "allow_custom")
