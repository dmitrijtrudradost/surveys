from app.database.models import Survey
from app.extensions import db
from app.surveys.templates_data import EVENT_FEEDBACK
from sqlalchemy import select
from tests.conftest import (
    confirm_link,
    create_draft,
    csrf_from,
    register,
    survey_payload,
    verification_path,
)


def test_event_feedback_template_and_public_form(client, app):
    home = client.get("/")
    assert home.status_code == 200
    home_html = home.get_data(as_text=True)
    assert "Опросы, которые можно отправить ссылкой" in home_html
    assert "Обратная связь о мероприятии" not in home_html

    register(client, "event-author@example.com")
    confirm_link(client, verification_path(app))
    blank = client.get("/surveys/new")
    assert "Обратная связь о мероприятии" not in blank.get_data(as_text=True)

    page = client.get("/surveys/new?template=event-feedback")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "Обратная связь о мероприятии" in html
    assert 'name="option_text_1_9" value="10"' in html
    assert "Скучно — Отлично" in html

    questions = [(item["text"], item["options"]) for item in EVENT_FEEDBACK["questions"]]
    created = client.post(
        "/surveys/new",
        data=survey_payload(html, EVENT_FEEDBACK["title"], questions, EVENT_FEEDBACK["description"]),
    )
    assert created.status_code in {302, 303}
    with app.app_context():
        survey = db.session.scalar(select(Survey).order_by(Survey.id.desc()))
        survey_id = survey.id
        token = survey.public_token
        assert len(survey.questions[1].options) == 10
    client.post(
        f"/surveys/{survey_id}/publish",
        data={"csrf_token": csrf_from(client.get(f"/surveys/{survey_id}").get_data(as_text=True))},
    )
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.88"
    public = guest.get(f"/survey/{token}")
    body = public.get_data(as_text=True)
    assert public.status_code == 200
    assert 'class="scale"' in body
    assert 'class="scale-mark"' in body
    assert "<select" in body
    assert "Скучно" in body
    assert "Отлично" in body
    assert "Городской фестиваль" in body


def test_plain_draft_stays_radio_buttons(client, app):
    register(client, "plain-author@example.com")
    confirm_link(client, verification_path(app))
    create_draft(client)
    with app.app_context():
        survey = db.session.scalar(select(Survey))
        survey_id = survey.id
        token = survey.public_token
    client.post(
        f"/surveys/{survey_id}/publish",
        data={"csrf_token": csrf_from(client.get(f"/surveys/{survey_id}").get_data(as_text=True))},
    )
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.89"
    body = guest.get(f"/survey/{token}").get_data(as_text=True)
    assert 'class="choice"' in body
    assert 'class="scale"' not in body
    assert "<select" not in body
