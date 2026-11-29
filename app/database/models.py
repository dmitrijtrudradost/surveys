from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.security import utcnow


def _aware() -> datetime:
    return utcnow()


class User(db.Model):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("email_normalized", name="uq_users_email_normalized"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    email_normalized: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_aware)

    surveys: Mapped[list["Survey"]] = relationship(back_populates="owner")


class Session(db.Model):
    __tablename__ = "sessions"
    __table_args__ = (UniqueConstraint("token_hash", name="uq_sessions_token_hash"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_aware)

    user: Mapped[User] = relationship()


class AuthToken(db.Model):
    __tablename__ = "auth_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_auth_tokens_token_hash"),
        CheckConstraint(
            "purpose IN ('verify_email', 'reset_password')",
            name="ck_auth_tokens_purpose",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class Survey(db.Model):
    __tablename__ = "surveys"
    __table_args__ = (
        UniqueConstraint("public_token", name="uq_surveys_public_token"),
        CheckConstraint("status IN ('draft', 'published', 'closed')", name="ck_surveys_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    public_token: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_aware)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped[User] = relationship(back_populates="surveys")
    questions: Mapped[list["Question"]] = relationship(
        back_populates="survey",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Question.position",
    )


class Question(db.Model):
    __tablename__ = "questions"
    __table_args__ = (
        UniqueConstraint("survey_id", "position", name="uq_questions_survey_position"),
        UniqueConstraint("id", "survey_id", name="uq_questions_id_survey"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(500), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    allow_custom: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")

    survey: Mapped[Survey] = relationship(back_populates="questions")
    options: Mapped[list["Option"]] = relationship(
        back_populates="question",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Option.position",
    )


class Option(db.Model):
    __tablename__ = "options"
    __table_args__ = (
        UniqueConstraint("question_id", "position", name="uq_options_question_position"),
        UniqueConstraint("id", "question_id", name="uq_options_id_question"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    text: Mapped[str] = mapped_column(String(200), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    question: Mapped[Question] = relationship(back_populates="options")


class Submission(db.Model):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("submission_key_hash", name="uq_submissions_key_hash"),
        UniqueConstraint("id", "survey_id", name="uq_submissions_id_survey"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    survey_id: Mapped[int] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    submission_key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_aware)

    survey: Mapped[Survey] = relationship()
    answers: Mapped[list["Answer"]] = relationship(
        back_populates="submission",
        passive_deletes=True,
        foreign_keys="Answer.submission_id",
    )


class Answer(db.Model):
    __tablename__ = "answers"
    __table_args__ = (
        UniqueConstraint("submission_id", "question_id", name="uq_answers_submission_question"),
        ForeignKeyConstraint(
            ["submission_id"],
            ["submissions.id"],
            name="fk_answers_submission_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name="fk_answers_question_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["option_id"],
            ["options.id"],
            name="fk_answers_option_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["submission_id", "survey_id"],
            ["submissions.id", "submissions.survey_id"],
            name="fk_answers_submission_survey",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["question_id", "survey_id"],
            ["questions.id", "questions.survey_id"],
            name="fk_answers_question_survey",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["option_id", "question_id"],
            ["options.id", "options.question_id"],
            name="fk_answers_option_question",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(option_id IS NOT NULL AND custom_text IS NULL) OR "
            "(option_id IS NULL AND custom_text IS NOT NULL AND length(btrim(custom_text)) > 0)",
            name="ck_answers_one_choice",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    submission_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    survey_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    question_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    option_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    custom_text: Mapped[str | None] = mapped_column(String(500), nullable=True)

    submission: Mapped[Submission] = relationship(
        back_populates="answers",
        foreign_keys=[submission_id],
    )


class EmailOutbox(db.Model):
    __tablename__ = "email_outbox"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'sent', 'failed')", name="ck_email_outbox_status"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=False), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_encrypted: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_aware)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_aware)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FixtureLink(db.Model):
    """Связь ключа фикстуры с внутренним id. Ключ фикстуры не является публичным токеном."""

    __tablename__ = "fixture_links"

    fixture_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ServiceHeartbeat(db.Model):
    __tablename__ = "service_heartbeats"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    beat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
