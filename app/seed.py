import json
import os
from datetime import datetime, timedelta
from pathlib import Path

from flask import current_app
from sqlalchemy import select
from werkzeug.security import generate_password_hash

from app.database.models import Answer, FixtureLink, Option, Question, Submission, Survey, User
from app.extensions import db
from app.security import sha256_text, utcnow
from app.surveys.services import generate_public_token


def import_fixtures(password: str, fixture_file: Path | None = None) -> list[dict]:
    if current_app.config["APP_ENV"] not in {"development", "staging", "test"}:
        raise SystemExit("seed-demo запрещён в production.")
    if not isinstance(password, str) or not 12 <= len(password) <= 128:
        raise SystemExit("Пароль демо-автора должен содержать от 12 до 128 символов.")
    path = fixture_file or Path(current_app.root_path).parent / "tests" / "fixtures" / "03-test-surveys.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    owner = _ensure_owner(password)
    results = []
    for survey_data in payload["surveys"]:
        survey = _ensure_survey(owner, survey_data)
        results.append(
            {
                "key": survey_data["key"],
                "id": survey.id,
                "token": survey.public_token,
                "url": f"{current_app.config['BASE_URL']}/survey/{survey.public_token}",
                "title": survey.title,
            }
        )
    return results


def _ensure_owner(password: str) -> User:
    email = current_app.config["DEMO_EMAIL"]
    link = db.session.get(FixtureLink, "demo-owner")
    user = db.session.get(User, link.entity_id) if link is not None else None
    if user is None:
        user = db.session.scalar(select(User).where(User.email_normalized == email))
    if user is None:
        user = User(
            email_normalized=email,
            password_hash=generate_password_hash(password),
            email_verified_at=utcnow(),
            created_at=utcnow(),
        )
        db.session.add(user)
        db.session.flush()
    if link is None or link.entity_id != user.id:
        db.session.merge(FixtureLink(fixture_key="demo-owner", entity_type="user", entity_id=user.id))
    db.session.commit()
    return user


def _ensure_survey(owner: User, survey_data: dict) -> Survey:
    link = db.session.get(FixtureLink, survey_data["key"])
    if link is not None:
        existing = db.session.get(Survey, link.entity_id)
        if existing is not None:
            return existing
        db.session.delete(link)
        db.session.flush()
    created_values = [
        datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
        for item in survey_data["sample_submissions"]
    ]
    first = min(created_values) if created_values else utcnow()
    survey = Survey(
        owner_id=owner.id,
        title=survey_data["title"],
        description=survey_data["description"],
        public_token=generate_public_token(),
        status="published",
        created_at=first - timedelta(hours=1),
        published_at=first - timedelta(minutes=1),
    )
    question_map: dict[str, Question] = {}
    option_map: dict[str, Option] = {}
    for position, question_data in enumerate(survey_data["questions"], start=1):
        question = Question(text=question_data["text"], position=position)
        for option_position, option_data in enumerate(question_data["options"], start=1):
            option = Option(text=option_data["text"], position=option_position)
            question.options.append(option)
            option_map[option_data["key"]] = option
        survey.questions.append(question)
        question_map[question_data["key"]] = question
    db.session.add(survey)
    db.session.flush()
    db.session.add(FixtureLink(fixture_key=survey_data["key"], entity_type="survey", entity_id=survey.id))
    for submission_data in survey_data["sample_submissions"]:
        created_at = datetime.fromisoformat(submission_data["created_at"].replace("Z", "+00:00"))
        submission = Submission(
            survey_id=survey.id,
            submission_key_hash=sha256_text(f"fixture:{submission_data['key']}"),
            created_at=created_at,
        )
        db.session.add(submission)
        db.session.flush()
        for answer in submission_data["answers"]:
            question = question_map[answer["question_key"]]
            option = option_map[answer["option_key"]]
            db.session.add(
                Answer(
                    submission_id=submission.id,
                    survey_id=survey.id,
                    question_id=question.id,
                    option_id=option.id,
                )
            )
        db.session.add(
            FixtureLink(
                fixture_key=submission_data["key"],
                entity_type="submission",
                entity_id=submission.id,
            )
        )
    db.session.commit()
    return survey


def demo_password_from_env() -> str:
    password = os.environ.get("DEMO_AUTHOR_PASSWORD", "")
    if password:
        return password
    raise SystemExit("Задайте DEMO_AUTHOR_PASSWORD. Пароль не хранится в репозитории.")
