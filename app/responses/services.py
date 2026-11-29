import secrets
from decimal import Decimal

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database.models import Answer, Question, Submission, Survey
from app.extensions import db
from app.security import sha256_text, utcnow

CUSTOM_VALUE = "custom"
CUSTOM_LIMIT = 500


class SubmitResult:
    def __init__(
        self,
        code: str,
        errors: list[str] | None = None,
        selections: dict | None = None,
        custom_texts: dict | None = None,
    ):
        self.code = code
        self.errors = errors or []
        self.selections = selections or {}
        self.custom_texts = custom_texts or {}


def issue_nonce(cookie_value: str | None) -> tuple[str, str | None]:
    serializer = _serializer("respondent-nonce")
    if cookie_value:
        try:
            data = serializer.loads(cookie_value, max_age=current_app.config["FORM_MAX_AGE_SECONDS"])
        except (BadSignature, SignatureExpired):
            data = None
        if isinstance(data, dict) and isinstance(data.get("n"), str) and len(data["n"]) >= 16:
            return data["n"], None
    nonce = secrets.token_urlsafe(24)
    return nonce, serializer.dumps({"n": nonce})


def issue_submission_key(survey: Survey, nonce: str) -> str:
    payload = {
        "v": 1,
        "sid": survey.id,
        "pt": survey.public_token,
        "n": nonce,
        "f": secrets.token_hex(16),
    }
    return _serializer("submission-key").dumps(payload)


def submit_response(survey: Survey, form, nonce: str | None) -> SubmitResult:
    keys = form.getlist("submission_key")
    if len(keys) != 1 or not keys[0]:
        return SubmitResult("invalid", ["Форма отправки повреждена. Обновите страницу."])
    raw_key = keys[0]
    digest = sha256_text(raw_key)
    existing = db.session.scalar(select(Submission).where(Submission.submission_key_hash == digest))
    if existing is not None:
        if existing.survey_id != survey.id:
            return SubmitResult("invalid", ["Форма не относится к этому опросу."])
        return SubmitResult("replay")

    serializer = _serializer("submission-key")
    try:
        data = serializer.loads(raw_key, max_age=current_app.config["FORM_MAX_AGE_SECONDS"])
    except SignatureExpired:
        return SubmitResult("expired", ["Срок формы истёк. Обновите страницу и заполните её снова."])
    except BadSignature:
        return SubmitResult("invalid", ["Форма отправки повреждена. Обновите страницу."])
    if (
        not isinstance(data, dict)
        or data.get("sid") != survey.id
        or data.get("pt") != survey.public_token
        or not nonce
        or data.get("n") != nonce
    ):
        return SubmitResult("invalid", ["Форма не совпадает с этой страницей. Обновите её и отправьте снова."])

    if survey.status == "closed":
        return SubmitResult("closed")
    if survey.status != "published":
        return SubmitResult("not_found")

    parsed = _parse_answers(survey, form)
    if parsed.errors:
        return parsed
    return _persist(survey.id, digest, parsed.selections)


def _parse_answers(survey: Survey, form) -> SubmitResult:
    questions = {question.id: question for question in survey.questions}
    selections: dict[int, str] = {}
    custom_raw: dict[int, str] = {}
    errors: list[str] = []
    allowed = {"csrf_token", "submission_key"}
    for key in form:
        if key in allowed:
            continue
        if key.startswith("custom_") and key[7:].isdigit():
            values = form.getlist(key)
            question_id = int(key[7:])
            if len(values) != 1 or question_id not in questions:
                errors.append(
                    "Форма содержит вопрос не из этого опроса."
                    if question_id not in questions or len(values) == 1
                    else "На каждый вопрос нужен ровно один ответ, без повтора поля."
                )
                continue
            custom_raw[question_id] = values[0]
            continue
        if not key.startswith("q_") or not key[2:].isdigit():
            errors.append("Форма содержит неизвестное поле.")
            continue
        values = form.getlist(key)
        if len(values) != 1:
            errors.append("На каждый вопрос нужен ровно один ответ, без повтора поля.")
            continue
        question_id = int(key[2:])
        if question_id not in questions:
            errors.append("Форма содержит вопрос не из этого опроса.")
            continue
        raw_option = values[0]
        if raw_option == CUSTOM_VALUE:
            if not questions[question_id].allow_custom:
                errors.append("Свой ответ для этого вопроса выключен.")
                continue
            selections[question_id] = CUSTOM_VALUE
            continue
        if not str(raw_option).isdigit():
            errors.append("Выбран неизвестный вариант ответа.")
            continue
        selections[question_id] = str(int(raw_option))
    if set(selections) != set(questions):
        errors.append("Нужно ответить на все вопросы.")
    option_map = {
        question.id: {option.id for option in question.options} for question in survey.questions
    }
    clean: dict[int, tuple[int | None, str | None]] = {}
    display: dict[int, str] = {}
    display_custom: dict[int, str] = {}
    for question_id, raw in selections.items():
        if raw == CUSTOM_VALUE:
            original = custom_raw.get(question_id, "")
            text = " ".join(original.split())
            display[question_id] = CUSTOM_VALUE
            display_custom[question_id] = original
            if not text:
                errors.append("Напишите свой ответ или выберите вариант.")
                continue
            if len(text) > CUSTOM_LIMIT:
                errors.append("Свой ответ длиннее 500 символов.")
                continue
            clean[question_id] = (None, text)
            continue
        option_id = int(raw)
        if option_id not in option_map.get(question_id, set()):
            errors.append("Выбранный вариант не относится к вопросу.")
            continue
        display[question_id] = str(option_id)
        clean[question_id] = (option_id, None)
    if errors:
        return SubmitResult("invalid", _unique(errors), display, display_custom)
    return SubmitResult("parsed", selections=clean)


def _persist(survey_id: int, digest: str, selections: dict[int, tuple[int | None, str | None]]) -> SubmitResult:
    try:
        survey = db.session.scalar(select(Survey).where(Survey.id == survey_id).with_for_update())
        existing = db.session.scalar(select(Submission).where(Submission.submission_key_hash == digest))
        if existing is not None and existing.survey_id == survey.id:
            db.session.rollback()
            return SubmitResult("replay")
        if survey.status != "published":
            db.session.rollback()
            return SubmitResult("closed" if survey.status == "closed" else "not_found")
        rows = db.session.execute(
            select(Question.id, Question.survey_id).where(Question.survey_id == survey.id)
        ).all()
        question_ids = {row[0] for row in rows}
        if set(selections) != question_ids:
            db.session.rollback()
            return SubmitResult("invalid", ["Состав вопросов изменился. Обновите страницу."])
        from app.database.models import Option

        option_rows = db.session.execute(
            select(Option.id, Option.question_id).where(Option.question_id.in_(question_ids))
        ).all()
        options_by_question: dict[int, set[int]] = {}
        for option_id, question_id in option_rows:
            options_by_question.setdefault(question_id, set()).add(option_id)
        for question_id, (option_id, custom_text) in selections.items():
            if option_id is None:
                if not custom_text:
                    db.session.rollback()
                    return SubmitResult("invalid", ["Напишите свой ответ или выберите вариант."])
                continue
            if option_id not in options_by_question.get(question_id, set()):
                db.session.rollback()
                return SubmitResult("invalid", ["Выбранный вариант не относится к вопросу."])
        submission = Submission(
            survey_id=survey.id,
            submission_key_hash=digest,
            created_at=utcnow(),
        )
        db.session.add(submission)
        db.session.flush()
        for question_id, (option_id, custom_text) in selections.items():
            db.session.add(
                Answer(
                    submission_id=submission.id,
                    survey_id=survey.id,
                    question_id=question_id,
                    option_id=option_id,
                    custom_text=custom_text,
                )
            )
        db.session.flush()
        hook = current_app.config.get("BEFORE_SUBMISSION_COMMIT")
        if hook is not None:
            hook()
        db.session.commit()
        return SubmitResult("created")
    except IntegrityError:
        db.session.rollback()
        existing = db.session.scalar(select(Submission).where(Submission.submission_key_hash == digest))
        if existing is not None and existing.survey_id == survey_id:
            return SubmitResult("replay")
        raise
    except Exception:
        db.session.rollback()
        raise


def _serializer(salt: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt=salt)


def _unique(errors: list[str]) -> list[str]:
    result = []
    for error in errors:
        if error not in result:
            result.append(error)
    return result


def placeholder_percent() -> Decimal:
    return Decimal("0.00")
