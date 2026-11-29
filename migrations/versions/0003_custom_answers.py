"""custom answer text

Revision ID: 0003_custom_answers
Revises: 0002_heartbeats
Create Date: 2026-11-26

"""

import sqlalchemy as sa

from alembic import op

revision = "0003_custom_answers"
down_revision = "0002_heartbeats"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("answers", sa.Column("custom_text", sa.String(500), nullable=True))
    op.alter_column("answers", "option_id", existing_type=sa.BigInteger(), nullable=True)
    op.create_check_constraint(
        "ck_answers_one_choice",
        "answers",
        "(option_id IS NOT NULL AND custom_text IS NULL) OR "
        "(option_id IS NULL AND custom_text IS NOT NULL AND length(btrim(custom_text)) > 0)",
    )


def downgrade():
    op.drop_constraint("ck_answers_one_choice", "answers", type_="check")
    op.execute("DELETE FROM answers WHERE option_id IS NULL")
    op.drop_column("answers", "custom_text")
    op.alter_column("answers", "option_id", existing_type=sa.BigInteger(), nullable=False)
