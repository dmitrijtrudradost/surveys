"""initial schema

Revision ID: 0001_initial
Revises:
Create Date: 2026-11-25

"""

import sqlalchemy as sa

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("email_normalized", sa.String(254), nullable=False),
        sa.Column("password_hash", sa.String(512), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email_normalized", name="uq_users_email_normalized"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_sessions_user_id", ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_sessions_token_hash"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_index("ix_sessions_expires_at", "sessions", ["expires_at"])
    op.create_table(
        "auth_tokens",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_auth_tokens_user_id", ondelete="CASCADE"),
        sa.UniqueConstraint("token_hash", name="uq_auth_tokens_token_hash"),
        sa.CheckConstraint("purpose IN ('verify_email', 'reset_password')", name="ck_auth_tokens_purpose"),
    )
    op.create_index("ix_auth_tokens_user_id", "auth_tokens", ["user_id"])
    op.create_index("ix_auth_tokens_expires_at", "auth_tokens", ["expires_at"])
    op.create_table(
        "surveys",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("owner_id", sa.BigInteger, nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text, nullable=False),
        sa.Column("public_token", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name="fk_surveys_owner_id", ondelete="CASCADE"),
        sa.UniqueConstraint("public_token", name="uq_surveys_public_token"),
        sa.CheckConstraint("status IN ('draft', 'published', 'closed')", name="ck_surveys_status"),
    )
    op.create_index("ix_surveys_owner_created_id", "surveys", ["owner_id", "created_at", "id"])
    op.create_table(
        "questions",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("survey_id", sa.BigInteger, nullable=False),
        sa.Column("text", sa.String(500), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["survey_id"], ["surveys.id"], name="fk_questions_survey_id", ondelete="CASCADE"),
        sa.UniqueConstraint("survey_id", "position", name="uq_questions_survey_position"),
        sa.UniqueConstraint("id", "survey_id", name="uq_questions_id_survey"),
    )
    op.create_table(
        "options",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("question_id", sa.BigInteger, nullable=False),
        sa.Column("text", sa.String(200), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.ForeignKeyConstraint(["question_id"], ["questions.id"], name="fk_options_question_id", ondelete="CASCADE"),
        sa.UniqueConstraint("question_id", "position", name="uq_options_question_position"),
        sa.UniqueConstraint("id", "question_id", name="uq_options_id_question"),
    )
    op.create_table(
        "submissions",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("survey_id", sa.BigInteger, nullable=False),
        sa.Column("submission_key_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["survey_id"], ["surveys.id"], name="fk_submissions_survey_id", ondelete="CASCADE"),
        sa.UniqueConstraint("submission_key_hash", name="uq_submissions_key_hash"),
        sa.UniqueConstraint("id", "survey_id", name="uq_submissions_id_survey"),
    )
    op.create_index("ix_submissions_survey_created_id", "submissions", ["survey_id", "created_at", "id"])
    op.create_table(
        "answers",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("submission_id", sa.BigInteger, nullable=False),
        sa.Column("survey_id", sa.BigInteger, nullable=False),
        sa.Column("question_id", sa.BigInteger, nullable=False),
        sa.Column("option_id", sa.BigInteger, nullable=False),
        sa.ForeignKeyConstraint(["submission_id"], ["submissions.id"], name="fk_answers_submission_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["question_id"], ["questions.id"], name="fk_answers_question_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["option_id"], ["options.id"], name="fk_answers_option_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["submission_id", "survey_id"],
            ["submissions.id", "submissions.survey_id"],
            name="fk_answers_submission_survey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["question_id", "survey_id"],
            ["questions.id", "questions.survey_id"],
            name="fk_answers_question_survey",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["option_id", "question_id"],
            ["options.id", "options.question_id"],
            name="fk_answers_option_question",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("submission_id", "question_id", name="uq_answers_submission_question"),
    )
    op.create_index("ix_answers_question_option", "answers", ["question_id", "option_id"])
    op.create_index("ix_answers_submission_survey", "answers", ["submission_id", "survey_id"])
    op.create_index("ix_answers_question_survey", "answers", ["question_id", "survey_id"])
    op.create_index("ix_answers_option_question", "answers", ["option_id", "question_id"])
    op.create_table(
        "email_outbox",
        sa.Column("id", sa.BigInteger, sa.Identity(always=False), primary_key=True),
        sa.Column("user_id", sa.BigInteger, nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("payload_encrypted", sa.Text),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_email_outbox_user_id", ondelete="CASCADE"),
        sa.CheckConstraint("status IN ('pending', 'sent', 'failed')", name="ck_email_outbox_status"),
    )
    op.create_index("ix_email_outbox_user_id", "email_outbox", ["user_id"])
    op.create_index("ix_email_outbox_status_next", "email_outbox", ["status", "next_attempt_at"])
    op.create_table(
        "fixture_links",
        sa.Column("fixture_key", sa.String(128), primary_key=True),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.BigInteger, nullable=False),
    )


def downgrade():
    op.drop_table("fixture_links")
    op.drop_table("email_outbox")
    op.drop_table("answers")
    op.drop_table("submissions")
    op.drop_table("options")
    op.drop_table("questions")
    op.drop_table("surveys")
    op.drop_table("auth_tokens")
    op.drop_table("sessions")
    op.drop_table("users")
