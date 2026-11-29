from app.errors import FormInvalid

TITLE_MAX = 200
DESCRIPTION_MAX = 2000
QUESTION_MIN = 1
QUESTION_MAX = 20
QUESTION_TEXT_MAX = 500
OPTION_MIN = 2
OPTION_MAX = 10
OPTION_TEXT_MAX = 200


def blank_survey_form() -> dict:
    return {
        "title": "",
        "description": "",
        "questions": [{"text": "", "options": ["", ""], "allow_custom": False}],
    }


def parse_survey_form(form) -> dict:
    errors: list[str] = []
    duplicate = False

    def single(name: str) -> str:
        nonlocal duplicate
        values = form.getlist(name)
        if len(values) > 1:
            duplicate = True
            return values[0]
        if not values:
            return ""
        return values[0]

    title = single("title")
    description = single("description")
    raw_count = single("question_count")
    try:
        question_count = int(raw_count)
    except (TypeError, ValueError):
        question_count = -1
    if question_count < QUESTION_MIN or question_count > QUESTION_MAX:
        errors.append(f"В опросе должно быть от {QUESTION_MIN} до {QUESTION_MAX} вопросов.")
        question_count = max(0, min(question_count, QUESTION_MAX)) if question_count > 0 else 0

    questions = []
    for index in range(question_count):
        text = single(f"question_text_{index}")
        raw_options = single(f"option_count_{index}")
        try:
            option_count = int(raw_options)
        except (TypeError, ValueError):
            option_count = -1
        options = []
        if option_count < 0 or option_count > OPTION_MAX:
            errors.append(f"У вопроса {index + 1} должно быть от {OPTION_MIN} до {OPTION_MAX} вариантов.")
            option_count = 0
        for option_index in range(option_count):
            options.append(single(f"option_text_{index}_{option_index}"))
        questions.append(
            {
                "text": text,
                "options": options,
                "allow_custom": single(f"allow_custom_{index}") == "1",
            }
        )

    if duplicate:
        errors.append("Повторяющееся поле формы не принято.")
    values = {"title": title, "description": description, "questions": questions or blank_survey_form()["questions"]}
    errors.extend(validate_survey_values(title, description, questions))
    if errors:
        raise FormInvalid(_unique(errors), values)
    return {
        "title": title.strip(),
        "description": description.strip(),
        "questions": [
            {
                "text": item["text"].strip(),
                "options": [option.strip() for option in item["options"]],
                "allow_custom": bool(item["allow_custom"]),
            }
            for item in questions
        ],
    }


def validate_survey_values(title: str, description: str, questions: list[dict]) -> list[str]:
    errors = []
    stripped_title = title.strip()
    stripped_description = description.strip()
    if not QUESTION_MIN <= len(stripped_title) <= TITLE_MAX:
        errors.append(f"Название должно содержать от 1 до {TITLE_MAX} символов.")
    if len(stripped_description) > DESCRIPTION_MAX:
        errors.append(f"Описание не длиннее {DESCRIPTION_MAX} символов.")
    if not QUESTION_MIN <= len(questions) <= QUESTION_MAX:
        errors.append(f"В опросе должно быть от {QUESTION_MIN} до {QUESTION_MAX} вопросов.")
    for index, question in enumerate(questions, start=1):
        text = question["text"].strip()
        if not 1 <= len(text) <= QUESTION_TEXT_MAX:
            errors.append(f"Текст вопроса {index} должен содержать от 1 до {QUESTION_TEXT_MAX} символов.")
        options = [option.strip() for option in question["options"]]
        if not OPTION_MIN <= len(options) <= OPTION_MAX:
            errors.append(f"У вопроса {index} должно быть от {OPTION_MIN} до {OPTION_MAX} вариантов.")
        else:
            normalized = []
            for option_index, option in enumerate(options, start=1):
                if not 1 <= len(option) <= OPTION_TEXT_MAX:
                    errors.append(
                        f"Вариант {option_index} вопроса {index} должен содержать от 1 до {OPTION_TEXT_MAX} символов."
                    )
                key = option.casefold()
                if key and key in normalized:
                    errors.append(f"В вопросе {index} варианты не должны повторяться без учёта регистра.")
                normalized.append(key)
    return _unique(errors)


def validate_stored_survey(survey) -> list[str]:
    questions = [
        {"text": question.text, "options": [option.text for option in question.options]}
        for question in survey.questions
    ]
    return validate_survey_values(survey.title, survey.description, questions)


def _unique(errors: list[str]) -> list[str]:
    result = []
    for error in errors:
        if error not in result:
            result.append(error)
    return result
