from datetime import timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select

from app.database.models import Answer, Option, Question, Submission
from app.extensions import db

PAGE_SIZE = 10


def quantize_percent(count: int, total: int) -> Decimal:
    if total <= 0:
        return Decimal("0.00")
    return (Decimal(count) * Decimal(100) / Decimal(total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def format_percent(value: Decimal) -> str:
    if value == 0:
        return "0%"
    return f"{value:.2f}".replace(".", ",") + "%"


def survey_report(survey_id: int, page: int) -> dict:
    submission_count = int(
        db.session.scalar(
            select(func.count()).select_from(Submission).where(Submission.survey_id == survey_id)
        )
        or 0
    )
    rows = db.session.execute(
        select(
            Question.id,
            Question.position,
            Question.text,
            Option.id,
            Option.position,
            Option.text,
            func.count(Answer.id),
        )
        .join(Option, Option.question_id == Question.id)
        .outerjoin(Answer, (Answer.option_id == Option.id) & (Answer.question_id == Question.id))
        .where(Question.survey_id == survey_id)
        .group_by(Question.id, Question.position, Question.text, Option.id, Option.position, Option.text)
        .order_by(Question.position, Option.position)
    ).all()
    custom_counts = dict(
        db.session.execute(
            select(Answer.question_id, func.count(Answer.id))
            .where(Answer.survey_id == survey_id, Answer.custom_text.is_not(None))
            .group_by(Answer.question_id)
        ).all()
    )
    questions: dict[int, dict] = {}
    for question_id, question_position, question_text, option_id, option_position, option_text, count in rows:
        bucket = questions.setdefault(
            question_id,
            {
                "id": question_id,
                "position": question_position,
                "text": question_text,
                "answer_count": 0,
                "options": [],
            },
        )
        choice_count = int(count)
        bucket["answer_count"] += choice_count
        bucket["options"].append(
            {
                "id": option_id,
                "position": option_position,
                "text": option_text,
                "count": choice_count,
            }
        )
    question_list = []
    for question in questions.values():
        extra = int(custom_counts.get(question["id"], 0))
        if extra:
            question["answer_count"] += extra
            question["options"].append(
                {
                    "id": None,
                    "position": 10**9,
                    "text": "Свой ответ",
                    "count": extra,
                }
            )
        total = question["answer_count"]
        for option in question["options"]:
            option["percentage"] = quantize_percent(option["count"], total)
            option["percentage_display"] = format_percent(option["percentage"])
        question_list.append(question)
    question_list.sort(key=lambda item: item["position"])

    if page < 1:
        page = 1
    pages = max(1, (submission_count + PAGE_SIZE - 1) // PAGE_SIZE) if submission_count else 1
    offset = (page - 1) * PAGE_SIZE
    submissions = []
    if submission_count and offset < submission_count:
        submissions = list(
            db.session.scalars(
                select(Submission)
                .where(Submission.survey_id == survey_id)
                .order_by(Submission.created_at.desc(), Submission.id.desc())
                .offset(offset)
                .limit(PAGE_SIZE)
            )
        )
    submission_ids = [item.id for item in submissions]
    answer_rows = []
    if submission_ids:
        answer_rows = db.session.execute(
            select(
                Answer.submission_id,
                Question.id,
                Question.position,
                Question.text,
                Option.position,
                Option.text,
                Answer.custom_text,
            )
            .join(Question, Question.id == Answer.question_id)
            .outerjoin(Option, Option.id == Answer.option_id)
            .where(Answer.submission_id.in_(submission_ids))
            .order_by(Question.position, Option.position)
        ).all()
    grouped: dict[int, list[dict]] = {item.id: [] for item in submissions}
    for submission_id, question_id, _question_position, question_text, _option_position, option_text, custom_text in answer_rows:
        grouped[submission_id].append(
            {
                "question_id": question_id,
                "question": question_text,
                "option": custom_text if custom_text else (option_text or ""),
            }
        )
    recent_items = []
    for index, submission in enumerate(submissions):
        created = submission.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        else:
            created = created.astimezone(timezone.utc)
        recent_items.append(
            {
                "id": submission.id,
                "number": submission_count - offset - index,
                "created_at": created,
                "created_iso": created.isoformat(),
                "created_label": created.strftime("%d.%m.%Y, %H:%M UTC"),
                "answers": grouped.get(submission.id, []),
            }
        )
    return {
        "submission_count": submission_count,
        "questions": question_list,
        "recent": {"page": page, "pages": pages, "items": recent_items},
    }


def survey_results_document(survey) -> dict:
    report = survey_report(survey.id, 1)
    submissions = list(
        db.session.scalars(
            select(Submission)
            .where(Submission.survey_id == survey.id)
            .order_by(Submission.created_at.asc(), Submission.id.asc())
        )
    )
    submission_ids = [item.id for item in submissions]
    answer_rows = []
    if submission_ids:
        answer_rows = db.session.execute(
            select(
                Answer.submission_id,
                Question.id,
                Question.position,
                Question.text,
                Option.id,
                Option.text,
                Answer.custom_text,
            )
            .join(Question, Question.id == Answer.question_id)
            .outerjoin(Option, Option.id == Answer.option_id)
            .where(Answer.submission_id.in_(submission_ids))
            .order_by(Question.position, Option.position)
        ).all()
    grouped: dict[int, list[dict]] = {item.id: [] for item in submissions}
    for submission_id, question_id, _position, question_text, option_id, option_text, custom_text in answer_rows:
        grouped[submission_id].append(
            {
                "question_id": question_id,
                "question": question_text,
                "option_id": option_id,
                "option": option_text,
                "custom_text": custom_text,
            }
        )
    questions = []
    for question in report["questions"]:
        questions.append(
            {
                "id": question["id"],
                "position": question["position"],
                "text": question["text"],
                "answer_count": question["answer_count"],
                "options": [
                    {
                        "id": option["id"],
                        "text": option["text"],
                        "count": option["count"],
                        "percentage": f"{option['percentage']:.2f}",
                    }
                    for option in question["options"]
                ],
            }
        )
    return {
        "survey": {
            "id": survey.id,
            "title": survey.title,
            "description": survey.description,
            "status": survey.status,
            "submission_count": report["submission_count"],
        },
        "questions": questions,
        "submissions": [
            {
                "id": item.id,
                "created_at": _utc(item.created_at).isoformat(),
                "answers": grouped.get(item.id, []),
            }
            for item in submissions
        ],
    }


def _utc(moment):
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)
