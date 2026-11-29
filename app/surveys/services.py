import secrets

from flask import current_app
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.database.models import Option, Question, Survey, User
from app.errors import ConflictError
from app.extensions import db
from app.security import utcnow
from app.surveys.validation import validate_stored_survey


def public_url(survey: Survey) -> str:
    return f"{current_app.config['BASE_URL']}/survey/{survey.public_token}"


def generate_public_token() -> str:
    for _ in range(5):
        token = secrets.token_urlsafe(32)
        exists = db.session.scalar(select(Survey.id).where(Survey.public_token == token))
        if exists is None:
            return token
    raise RuntimeError("Не удалось создать уникальный токен опроса.")


def load_owned(survey_id: int, owner_id: int) -> Survey | None:
    survey = db.session.scalar(
        select(Survey)
        .where(Survey.id == survey_id)
        .options(selectinload(Survey.questions).selectinload(Question.options))
    )
    if survey is None or survey.owner_id != owner_id:
        return None
    return survey


def list_owned(owner_id: int) -> list[Survey]:
    return list(
        db.session.scalars(
            select(Survey)
            .where(Survey.owner_id == owner_id)
            .order_by(Survey.created_at.desc(), Survey.id.desc())
        )
    )


def create_survey(owner_id: int, data: dict) -> Survey:
    for _ in range(3):
        survey = Survey(
            owner_id=owner_id,
            title=data["title"],
            description=data["description"],
            public_token=generate_public_token(),
            status="draft",
            created_at=utcnow(),
        )
        _replace_questions(survey, data["questions"])
        db.session.add(survey)
        try:
            db.session.commit()
            return survey
        except IntegrityError:
            db.session.rollback()
    raise RuntimeError("Не удалось сохранить опрос из-за коллизии токена.")


def update_survey(survey_id: int, owner_id: int, data: dict) -> Survey:
    survey = _lock_owned(survey_id, owner_id)
    if survey.status != "draft":
        db.session.rollback()
        raise ConflictError("Редактировать можно только черновик.")
    survey.title = data["title"]
    survey.description = data["description"]
    for question in list(survey.questions):
        db.session.delete(question)
    db.session.flush()
    _replace_questions(survey, data["questions"])
    db.session.commit()
    return survey


def publish_survey(survey_id: int, owner_id: int) -> Survey:
    survey = _lock_owned(survey_id, owner_id)
    user = db.session.get(User, owner_id)
    if survey.status != "draft":
        db.session.rollback()
        raise ConflictError("Публиковать можно только черновик.")
    if user is None or user.email_verified_at is None:
        db.session.rollback()
        raise ConflictError("Публикация доступна после подтверждения email.")
    errors = validate_stored_survey(survey)
    if errors:
        db.session.rollback()
        raise ConflictError(" ".join(errors))
    survey.status = "published"
    survey.published_at = utcnow()
    db.session.commit()
    return survey


def close_survey(survey_id: int, owner_id: int) -> Survey:
    survey = _lock_owned(survey_id, owner_id)
    if survey.status == "closed":
        db.session.rollback()
        raise ConflictError("Опрос уже закрыт.")
    if survey.status != "published":
        db.session.rollback()
        raise ConflictError("Закрыть можно только опубликованный опрос.")
    survey.status = "closed"
    survey.closed_at = utcnow()
    db.session.commit()
    return survey


def copy_survey(survey_id: int, owner_id: int) -> Survey:
    source = load_owned(survey_id, owner_id)
    if source is None:
        raise ConflictError("Опрос не найден.")
    title = f"Копия: {source.title}".strip()
    if len(title) > 200:
        title = title[:200].rstrip() or "Копия"
    data = {
        "title": title,
        "description": source.description,
        "questions": [
            {
                "text": question.text,
                "options": [option.text for option in question.options],
                "allow_custom": question.allow_custom,
            }
            for question in source.questions
        ],
    }
    return create_survey(owner_id, data)


def delete_survey(survey_id: int, owner_id: int) -> None:
    result = db.session.execute(
        delete(Survey).where(Survey.id == survey_id, Survey.owner_id == owner_id)
    )
    if result.rowcount != 1:
        db.session.rollback()
        raise ConflictError("Опрос не найден.")
    db.session.commit()


def find_public(token: str) -> Survey | None:
    return db.session.scalar(
        select(Survey)
        .where(Survey.public_token == token)
        .options(selectinload(Survey.questions).selectinload(Question.options))
    )


def _lock_owned(survey_id: int, owner_id: int) -> Survey:
    survey = db.session.scalar(
        select(Survey)
        .where(Survey.id == survey_id)
        .options(selectinload(Survey.questions).selectinload(Question.options))
        .with_for_update()
    )
    if survey is None or survey.owner_id != owner_id:
        db.session.rollback()
        raise ConflictError("Опрос не найден.")
    return survey


def _replace_questions(survey: Survey, questions: list[dict]) -> None:
    for position, question_data in enumerate(questions, start=1):
        question = Question(
            text=question_data["text"],
            position=position,
            allow_custom=bool(question_data.get("allow_custom")),
        )
        for option_position, option_text in enumerate(question_data["options"], start=1):
            question.options.append(Option(text=option_text, position=option_position))
        survey.questions.append(question)
