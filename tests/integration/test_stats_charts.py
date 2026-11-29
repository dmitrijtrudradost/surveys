import re

from app.database.models import Survey
from app.extensions import db
from sqlalchemy import select
from tests.conftest import confirm_link, create_draft, csrf_from, register, verification_path


def test_stats_charts_use_table_data_and_stay_on_this_page(client, app):
    register(client, "charts@example.com")
    confirm_link(client, verification_path(app))
    create_draft(
        client,
        title="Диаграммы",
        questions=[
            ("Как <вам> & площадь?", ["<b>Да</b>", "Нет"]),
            ("Оценка", ["1", "2", "3"]),
        ],
    )
    with app.app_context():
        survey = db.session.scalar(select(Survey).where(Survey.title == "Диаграммы"))
        survey.questions[0].allow_custom = True
        db.session.commit()
        survey_id = survey.id
        token = survey.public_token
        question_ids = [question.id for question in survey.questions]
        scale_option = survey.questions[1].options[1].id

    client.post(
        f"/surveys/{survey_id}/publish",
        data={"csrf_token": csrf_from(client.get(f"/surveys/{survey_id}").get_data(as_text=True))},
    )
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.45"
    form = guest.get(f"/survey/{token}")
    form_html = form.get_data(as_text=True)
    submitted = guest.post(
        f"/survey/{token}",
        data={
            "csrf_token": csrf_from(form_html),
            "submission_key": re.search(r'name="submission_key" value="([^"]+)"', form_html).group(1),
            f"q_{question_ids[0]}": "custom",
            f"custom_{question_ids[0]}": "Свой вариант & <текст>",
            f"q_{question_ids[1]}": str(scale_option),
        },
    )
    assert submitted.status_code == 303

    stats = client.get(f"/surveys/{survey_id}/stats")
    html = stats.get_data(as_text=True)
    assert stats.status_code == 200
    assert "Точные значения" in html
    assert "Полосы" in html
    assert "Кольцевая" in html
    assert "Полярная" in html
    assert "Столбцы" in html
    assert 'data-default="bars"' in html
    assert 'data-default="columns"' in html
    assert 'data-custom="1"' in html
    assert 'data-count="1"' in html
    assert 'data-count="0"' in html
    assert 'data-percent="100.00"' in html
    assert 'data-percent="0.00"' in html
    assert 'role="radiogroup"' in html
    assert 'id="chart-' in html
    assert "Длина сектора показывает долю ответов" in html
    assert "vendor/chartjs/chart.umd.js" in html
    assert "survey-charts.js" in html
    assert "&lt;b&gt;Да&lt;/b&gt;" in html
    assert "Как &lt;вам&gt;" in html
    assert "Свой вариант &amp; &lt;текст&gt;" in html
    assert "Показать анкеты (1)" in html
    assert "Заполненные анкеты" in html
    assert "Развернуть все" in html
    assert "Свернуть все" in html
    assert "Анкета 1" in html
    assert "Карточки" in html
    assert ">Таблица</button>" in html
    assert "survey-responses.js" in html
    assert "<script>alert" not in html

    home = client.get("/")
    assert "chart.umd.js" not in home.get_data(as_text=True)
    library = client.get("/static/vendor/chartjs/chart.umd.js")
    assert library.status_code == 200
    assert b"Chart.js v4.4.6" in library.data

    exported = client.get(f"/surveys/{survey_id}/results.json")
    assert exported.status_code == 200
    assert exported.mimetype.startswith("application/json")

    create_draft(client, title="Пустой опрос", questions=[("Тишина?", ["Да", "Нет"])])
    with app.app_context():
        empty = db.session.scalar(select(Survey).where(Survey.title == "Пустой опрос"))
        empty_id = empty.id
    client.post(
        f"/surveys/{empty_id}/publish",
        data={"csrf_token": csrf_from(client.get(f"/surveys/{empty_id}").get_data(as_text=True))},
    )
    empty_html = client.get(f"/surveys/{empty_id}/stats").get_data(as_text=True)
    assert "Пока никто не ответил" in empty_html
    assert 'data-count="0"' in empty_html
    assert 'data-percent="0.00"' in empty_html
    assert "Точные значения" in empty_html
