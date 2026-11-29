EVENT_FEEDBACK = {
    "title": "Обратная связь о мероприятии",
    "description": "Расскажите, как прошло событие: что запомнилось и что стоит изменить в следующий раз.",
    "questions": [
        {
            "text": "На каком мероприятии вы были?",
            "options": [
                "Городской фестиваль",
                "Лекция в библиотеке",
                "Воркшоп для соседей",
                "Концерт во дворе",
                "Встреча клуба",
            ],
            "allow_custom": False,
        },
        {
            "text": "Насколько мероприятие было интересным?\nСкучно — Отлично",
            "options": [str(number) for number in range(1, 11)],
            "allow_custom": False,
        },
        {
            "text": "Какое впечатление осталось после?\nНикакого — Хочется ещё",
            "options": [str(number) for number in range(1, 11)],
            "allow_custom": False,
        },
        {
            "text": "Насколько это было полезно?\nБесполезно — Определённо полезно",
            "options": [str(number) for number in range(1, 11)],
            "allow_custom": False,
        },
        {
            "text": "Что запомнилось сильнее всего?",
            "options": ["Программа", "Люди и общение"],
            "allow_custom": False,
        },
    ],
}

SURVEY_TEMPLATES = {"event-feedback": EVENT_FEEDBACK}
