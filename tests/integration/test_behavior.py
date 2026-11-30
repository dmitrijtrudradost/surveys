import re
import threading

import pytest
from app import create_app
from app.database.models import Answer, Submission, Survey, User
from app.extensions import db
from app.notifications.worker import process_one
from app.responses.services import submit_response
from app.seed import import_fixtures
from app.surveys.services import close_survey
from sqlalchemy import func, select
from tests.conftest import (
    PASSWORD,
    confirm_link,
    create_draft,
    csrf_from,
    login,
    register,
    verification_path,
)
from werkzeug.datastructures import MultiDict


def test_register_login_logout_and_duplicate_email(client, app):
    created = register(client, "Author@Example.com")
    assert "Аккаунт создан" in created.get_data(as_text=True)
    client.post("/auth/logout", data={"csrf_token": csrf_from(client.get("/dashboard").get_data(as_text=True))})
    again = register(client, "author@example.com")
    assert again.status_code == 200
    assert "уже есть" in again.get_data(as_text=True)
    bad = login(client, "author@example.com", "wrong-password-here")
    assert "Неверный email или пароль" in bad.get_data(as_text=True)
    good = login(client, "author@example.com")
    assert "Ваши опросы" in good.get_data(as_text=True)
    page = client.get("/dashboard")
    token = csrf_from(page.get_data(as_text=True))
    logged_out = client.post("/auth/logout", data={"csrf_token": token}, follow_redirects=False)
    assert logged_out.status_code == 302
    hidden = client.get("/dashboard")
    assert hidden.status_code == 302
    assert "/auth/login" in hidden.headers["Location"]


def test_csrf_is_enforced(client, app):
    assert app.config["WTF_CSRF_ENABLED"] is True
    rejected = client.post(
        "/auth/register",
        data={"email": "csrf@example.com", "password": PASSWORD, "password_confirm": PASSWORD},
    )
    assert rejected.status_code == 400
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(User)) == 0


def test_open_redirect_and_base_url(client, app):
    register(client, "owner@example.com")
    client.post("/auth/logout", data={"csrf_token": csrf_from(client.get("/dashboard").get_data(as_text=True))})
    page = client.get("/auth/login?next=https://evil.example/phish")
    response = client.post(
        "/auth/login",
        data={
            "csrf_token": csrf_from(page.get_data(as_text=True)),
            "email": "owner@example.com",
            "password": PASSWORD,
            "next": "https://evil.example/phish",
        },
    )
    assert response.status_code == 302
    assert "evil.example" not in response.headers["Location"]
    original = app.config["BASE_URL"]
    app.config["BASE_URL"] = "http://surveys.local"
    try:
        create_draft(client, title="<script>alert(1)</script>")
        with app.app_context():
            survey = db.session.scalar(select(Survey))
            survey_id = survey.id
        detail = client.get(f"/surveys/{survey_id}")
        html = detail.get_data(as_text=True)
        assert "http://surveys.local/survey/" in html
        assert "<script>alert(1)</script>" not in html
        assert "&lt;script&gt;" in html
    finally:
        app.config["BASE_URL"] = original


def test_email_verification_get_does_not_consume_and_publish_requires_it(client, app):
    register(client, "author@example.com")
    path = verification_path(app)
    preview = client.get(path)
    assert preview.status_code == 200
    with app.app_context():
        user = db.session.scalar(select(User))
        assert user.email_verified_at is None
    create_draft(client)
    with app.app_context():
        survey_id = db.session.scalar(select(Survey.id))
    publish = client.post(f"/surveys/{survey_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    assert publish.status_code == 302
    with app.app_context():
        assert db.session.get(Survey, survey_id).status == "draft"
    confirm_link(client, path)
    with app.app_context():
        assert db.session.scalar(select(User).where(User.email_normalized == "author@example.com")).email_verified_at is not None
    client.post(f"/surveys/{survey_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    with app.app_context():
        assert db.session.get(Survey, survey_id).status == "published"


def test_password_reset_same_response_and_revokes_sessions(client, app):
    register(client, "author@example.com")
    confirm_link(client, verification_path(app))
    missing = client.post(
        "/auth/reset",
        data={"csrf_token": _csrf(client, "/auth/reset"), "email": "missing@example.com"},
    )
    known = client.post(
        "/auth/reset",
        data={"csrf_token": _csrf(client, "/auth/reset"), "email": "author@example.com"},
    )
    assert missing.status_code == known.status_code
    assert missing.get_data(as_text=True) == known.get_data(as_text=True)
    path = verification_path(app)
    assert path.startswith("/auth/reset/")
    preview = client.get(path)
    with app.app_context():
        user = db.session.scalar(select(User))
        old_hash = user.password_hash
    assert "Новый пароль" in preview.get_data(as_text=True)
    assert old_hash
    new_password = "replacement-pass-1"
    client.post(
        path,
        data={
            "csrf_token": csrf_from(preview.get_data(as_text=True)),
            "password": new_password,
            "password_confirm": new_password,
        },
    )
    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 302
    logged = login(client, "author@example.com", new_password)
    assert "Ваши опросы" in logged.get_data(as_text=True)


def test_logged_in_user_can_create_a_new_password(client, app):
    register(client, "author@example.com")
    confirm_link(client, verification_path(app))
    page = client.get("/auth/account")
    html = page.get_data(as_text=True)
    assert "Создать новый пароль" in html
    assert "Забыл пароль" in html
    mismatch = client.post(
        "/auth/account/password",
        data={
            "csrf_token": csrf_from(html),
            "current_password": PASSWORD,
            "password": "replacement-pass-1",
            "password_confirm": "other-password-1",
        },
    )
    assert mismatch.status_code == 400
    changed = client.post(
        "/auth/account/password",
        data={
            "csrf_token": _csrf(client, "/auth/account"),
            "current_password": PASSWORD,
            "password": "replacement-pass-1",
            "password_confirm": "replacement-pass-1",
        },
    )
    assert changed.status_code == 302
    assert client.get("/dashboard").status_code == 200
    client.post("/auth/logout", data={"csrf_token": _csrf(client, "/dashboard")})
    again = login(client, "author@example.com", "replacement-pass-1")
    assert "Ваши опросы" in again.get_data(as_text=True)


def test_owner_isolation_and_public_token_rules(client, app):
    register(client, "first@example.com")
    confirm_link(client, verification_path(app))
    create_draft(client, title="Первый опрос", questions=[("Вопрос один?", ["Альфа", "Бета"]), ("Вопрос два?", ["Да", "Нет"])])
    create_draft(client, title="Второй опрос")
    with app.app_context():
        surveys = list(db.session.scalars(select(Survey).order_by(Survey.id)))
        assert len({item.public_token for item in surveys}) == 2
        first, second = surveys
        first_id, second_token = first.id, second.public_token
        draft_token = first.public_token
    assert client.get(f"/survey/{draft_token}").status_code == 404
    client.post(f"/surveys/{first_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{first_id}")})
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.20"
    assert guest.get(f"/survey/{draft_token}").status_code == 200
    assert guest.get("/survey/missing-token").status_code == 404
    assert guest.get(f"/surveys/{first_id}").status_code == 302
    other = app.test_client()
    other.environ_base["REMOTE_ADDR"] = "192.0.2.21"
    register(other, "second@example.com")
    assert other.get(f"/surveys/{first_id}").status_code == 404
    assert other.get(f"/surveys/{first_id}/stats").status_code == 404
    assert second_token


def test_submission_validation_idempotency_and_statistics(client, app):
    register(client, "author@example.com")
    confirm_link(client, verification_path(app))
    create_draft(
        client,
        title="Три варианта",
        questions=[("Какой вариант?", ["Первый", "Второй", "Третий"])],
    )
    with app.app_context():
        survey = db.session.scalar(select(Survey))
        survey_id = survey.id
        token = survey.public_token
    client.post(f"/surveys/{survey_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.30"
    _answer(app, guest, token, [0])
    _answer(app, guest, token, [0])
    _answer(app, guest, token, [1])
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Submission)) == 3
        assert db.session.scalar(select(func.count()).select_from(Answer)) == 3
    stats = client.get(f"/surveys/{survey_id}/stats")
    html = stats.get_data(as_text=True)
    assert "Заполнено анкет" in html
    assert 'data-count="2"' in html
    assert 'data-count="1"' in html
    assert 'data-count="0"' in html
    assert 'data-percent="66.67"' in html
    assert 'data-percent="33.33"' in html
    assert 'data-percent="0.00"' in html

    page = guest.get(f"/survey/{token}")
    body = page.get_data(as_text=True)
    key = re.search(r'name="submission_key" value="([^"]+)"', body).group(1)
    question_id, option_ids = _ids(app, survey_id)
    payload = MultiDict(
        [
            ("csrf_token", csrf_from(body)),
            ("submission_key", key),
            (f"q_{question_id}", str(option_ids[0])),
            (f"q_{question_id}", str(option_ids[1])),
        ]
    )
    rejected = guest.post(f"/survey/{token}", data=payload)
    assert rejected.status_code == 400
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Submission)) == 3

    missing = guest.get(f"/survey/{token}")
    missing_html = missing.get_data(as_text=True)
    missing_key = re.search(r'name="submission_key" value="([^"]+)"', missing_html).group(1)
    no_answer = guest.post(
        f"/survey/{token}",
        data={"csrf_token": csrf_from(missing_html), "submission_key": missing_key, "extra": "1"},
    )
    assert no_answer.status_code == 400

    foreign = guest.get(f"/survey/{token}")
    foreign_html = foreign.get_data(as_text=True)
    foreign_key = re.search(r'name="submission_key" value="([^"]+)"', foreign_html).group(1)
    guest.post(
        f"/survey/{token}",
        data={
            "csrf_token": csrf_from(foreign_html),
            "submission_key": foreign_key,
            "q_999999": str(option_ids[0]),
        },
    )
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Submission)) == 3


def test_repeat_same_form_and_close_race(client, app):
    register(client, "author@example.com")
    confirm_link(client, verification_path(app))
    create_draft(client, questions=[("Вопрос?", ["Да", "Нет"])])
    with app.app_context():
        survey = db.session.scalar(select(Survey))
        survey_id, token = survey.id, survey.public_token
    client.post(f"/surveys/{survey_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.40"
    page = guest.get(f"/survey/{token}")
    html = page.get_data(as_text=True)
    question_id, option_ids = _ids(app, survey_id)
    data = {
        "csrf_token": csrf_from(html),
        "submission_key": re.search(r'name="submission_key" value="([^"]+)"', html).group(1),
        f"q_{question_id}": str(option_ids[0]),
    }
    first = guest.post(f"/survey/{token}", data=data)
    second = guest.post(f"/survey/{token}", data=data)
    assert first.status_code == 303
    assert second.status_code == 303
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Submission)) == 1
    fresh = guest.get(f"/survey/{token}")
    fresh_html = fresh.get_data(as_text=True)
    unused_key = re.search(r'name="submission_key" value="([^"]+)"', fresh_html).group(1)
    client.post(f"/surveys/{survey_id}/close", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    replay = guest.post(f"/survey/{token}", data=data)
    assert replay.status_code == 303
    closed_page = guest.get(f"/survey/{token}")
    assert "завершён" in closed_page.get_data(as_text=True).lower()
    closed_post = guest.post(
        f"/survey/{token}",
        data={
            "csrf_token": csrf_from(fresh_html),
            "submission_key": unused_key,
            f"q_{question_id}": str(option_ids[0]),
        },
    )
    assert closed_post.status_code == 409
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Submission)) == 1


def test_rollback_leaves_no_partial_answers(app, client):
    register(client, "author@example.com")
    confirm_link(client, verification_path(app))
    create_draft(client, questions=[("Вопрос?", ["Да", "Нет"])])
    with app.app_context():
        survey = db.session.scalar(select(Survey))
        survey_id, token = survey.id, survey.public_token
    client.post(f"/surveys/{survey_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.41"
    page = guest.get(f"/survey/{token}")
    html = page.get_data(as_text=True)
    question_id, option_ids = _ids(app, survey_id)

    def explode():
        raise RuntimeError("save failed")

    app.config["BEFORE_SUBMISSION_COMMIT"] = explode
    try:
        failed = guest.post(
            f"/survey/{token}",
            data={
                "csrf_token": csrf_from(html),
                "submission_key": re.search(r'name="submission_key" value="([^"]+)"', html).group(1),
                f"q_{question_id}": str(option_ids[0]),
            },
        )
        assert failed.status_code >= 500
    finally:
        app.config["BEFORE_SUBMISSION_COMMIT"] = None
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Submission)) == 0
        assert db.session.scalar(select(func.count()).select_from(Answer)) == 0


def test_close_and_submit_do_not_leave_partial_rows(app, client):
    register(client, "author@example.com")
    confirm_link(client, verification_path(app))
    create_draft(client, questions=[("Вопрос?", ["Да", "Нет"]), ("Ещё?", ["Один", "Два"])])
    with app.app_context():
        survey = db.session.scalar(select(Survey))
        survey_id = survey.id
        token = survey.public_token
        owner_id = survey.owner_id
    client.post(f"/surveys/{survey_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.42"
    page = guest.get(f"/survey/{token}")
    html = page.get_data(as_text=True)
    question_ids = []
    with app.app_context():
        survey = db.session.get(Survey, survey_id)
        pairs = []
        for question in survey.questions:
            question_ids.append(question.id)
            pairs.append((question.id, question.options[0].id))
    form = MultiDict(
        [
            ("csrf_token", csrf_from(html)),
            ("submission_key", re.search(r'name="submission_key" value="([^"]+)"', html).group(1)),
        ]
    )
    for question_id, option_id in pairs:
        form.add(f"q_{question_id}", str(option_id))
    barrier = threading.Barrier(2)
    errors = []

    def send():
        try:
            with app.app_context():
                barrier.wait(timeout=5)
                current = db.session.get(Survey, survey_id)
                submit_response(current, form, _nonce(app, guest))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            with app.app_context():
                db.session.remove()

    def close():
        try:
            with app.app_context():
                barrier.wait(timeout=5)
                close_survey(survey_id, owner_id)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            with app.app_context():
                db.session.remove()

    threads = [threading.Thread(target=send), threading.Thread(target=close)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert errors == []
    with app.app_context():
        submissions = db.session.scalar(select(func.count()).select_from(Submission))
        answers = db.session.scalar(select(func.count()).select_from(Answer))
        assert submissions in {0, 1}
        assert answers == submissions * 2


def test_pagination_order(client, app):
    register(client, "author@example.com")
    confirm_link(client, verification_path(app))
    create_draft(client, questions=[("Вопрос?", ["Да", "Нет"])])
    with app.app_context():
        survey = db.session.scalar(select(Survey))
        survey_id, token = survey.id, survey.public_token
    client.post(f"/surveys/{survey_id}/publish", data={"csrf_token": _csrf(client, f"/surveys/{survey_id}")})
    guest = app.test_client()
    guest.environ_base["REMOTE_ADDR"] = "192.0.2.50"
    for _ in range(11):
        _answer(app, guest, token, [0])
    first = client.get(f"/surveys/{survey_id}/stats?page=1")
    second = client.get(f"/surveys/{survey_id}/stats?page=2")
    assert first.get_data(as_text=True).count('class="response-card"') == 10
    assert second.get_data(as_text=True).count('class="response-card"') == 1


def test_second_app_sees_postgres_rows(client, app):
    register(client, "author@example.com")
    create_draft(client, title="Сохраняется в PostgreSQL")
    other = create_app(
        {
            "APP_ENV": "test",
            "TESTING": True,
            "SECRET_KEY": app.config["SECRET_KEY"],
            "SQLALCHEMY_DATABASE_URI": app.config["SQLALCHEMY_DATABASE_URI"],
            "BASE_URL": app.config["BASE_URL"],
            "REDIS_URL": app.config["REDIS_URL"],
            "OUTBOX_ENCRYPTION_KEY": app.config["OUTBOX_ENCRYPTION_KEY"],
            "RATELIMIT_ENABLED": True,
        }
    )
    with other.app_context():
        titles = list(db.session.scalars(select(Survey.title)))
        assert "Сохраняется в PostgreSQL" in titles
        db.session.remove()


def test_worker_retries_then_clears_payload(client, app, caplog):
    register(client, "author@example.com")
    calls = {"count": 0}

    def sender(payload):
        calls["count"] += 1
        if calls["count"] == 1:
            raise TimeoutError("smtp down")

    app.extensions["smtp_sender"] = sender
    with app.app_context():
        assert process_one() is True
        from app.database.models import EmailOutbox

        row = db.session.scalar(select(EmailOutbox))
        assert row.status == "pending"
        assert row.attempts == 1
        assert row.payload_encrypted
        row.next_attempt_at = row.created_at
        db.session.commit()
        assert process_one() is True
        db.session.refresh(row)
        assert row.status == "sent"
        assert row.payload_encrypted is None
    assert "author@example.com" not in caplog.text
    app.extensions.pop("smtp_sender", None)


def test_rate_limit_429_and_503(app):
    limited = app.test_client()
    limited.environ_base["REMOTE_ADDR"] = "198.51.100.10"
    for index in range(5):
        page = limited.get("/auth/login")
        response = limited.post(
            "/auth/login",
            data={
                "csrf_token": csrf_from(page.get_data(as_text=True)),
                "email": "person@example.com",
                "password": "wrong-password-1",
            },
        )
        assert response.status_code == 200, index
    page = limited.get("/auth/login")
    blocked = limited.post(
        "/auth/login",
        data={
            "csrf_token": csrf_from(page.get_data(as_text=True)),
            "email": "person@example.com",
            "password": "wrong-password-1",
        },
    )
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"]
    other = app.test_client()
    other.environ_base["REMOTE_ADDR"] = "198.51.100.10"
    other_page = other.get("/auth/login")
    shared = other.post(
        "/auth/login",
        data={
            "csrf_token": csrf_from(other_page.get_data(as_text=True)),
            "email": "person@example.com",
            "password": "wrong-password-1",
        },
    )
    assert shared.status_code == 429
    original = app.config["REDIS_URL"]
    app.config["REDIS_URL"] = "redis://127.0.0.1:6399/0"
    app.extensions.pop("redis_client", None)
    try:
        home = limited.get("/")
        assert home.status_code == 200
        page = limited.get("/auth/login")
        down = limited.post(
            "/auth/login",
            data={
                "csrf_token": csrf_from(page.get_data(as_text=True)),
                "email": "other@example.com",
                "password": "wrong-password-1",
            },
        )
        assert down.status_code == 503
    finally:
        app.config["REDIS_URL"] = original
        app.extensions.pop("redis_client", None)


def test_seed_matches_expected_and_is_idempotent(app):
    import json
    from decimal import Decimal

    from app.analytics.services import survey_report
    from app.database.models import FixtureLink

    password = "demo-author-pass"
    with app.app_context():
        first = import_fixtures(password)
        second = import_fixtures(password)
        assert [item["token"] for item in first] == [item["token"] for item in second]
        payload = json.loads((app.root_path and __import__("pathlib").Path(app.root_path).parent / "tests" / "fixtures" / "03-test-surveys.json").read_text(encoding="utf-8"))
        assert payload["expected_totals"]["submission_count"] == db.session.scalar(select(func.count()).select_from(Submission))
        for survey_data in payload["surveys"]:
            link = db.session.get(FixtureLink, survey_data["key"])
            report = survey_report(link.entity_id, 1)
            assert report["submission_count"] == survey_data["expected"]["submission_count"]
            for expected_question, actual in zip(survey_data["expected"]["question_statistics"], report["questions"], strict=True):
                assert actual["answer_count"] == expected_question["answer_count"]
                for expected_option, option in zip(expected_question["options"], actual["options"], strict=True):
                    assert option["count"] == expected_option["count"]
                    assert option["percentage"] == Decimal(str(expected_option["percentage"]))
            page_ids = [item["id"] for item in report["recent"]["items"]]
            page_keys = [
                db.session.scalar(select(FixtureLink.fixture_key).where(FixtureLink.entity_id == item_id, FixtureLink.entity_type == "submission"))
                for item_id in page_ids
            ]
            assert page_keys == survey_data["expected"]["latest_page_1"]
            second_page = survey_report(link.entity_id, 2)
            second_keys = [
                db.session.scalar(select(FixtureLink.fixture_key).where(FixtureLink.entity_id == item["id"], FixtureLink.entity_type == "submission"))
                for item in second_page["recent"]["items"]
            ]
            assert second_keys == survey_data["expected"]["latest_page_2"]
        social = db.session.get(FixtureLink, "social")
        from app.surveys.services import copy_survey

        owner = db.session.get(User, db.session.get(Survey, social.entity_id).owner_id)
        copied = copy_survey(social.entity_id, owner.id)
        empty = survey_report(copied.id, 1)
        assert empty["submission_count"] == 0
        assert all(option["percentage"] == Decimal("0.00") for question in empty["questions"] for option in question["options"])
    app.config["APP_ENV"] = "production"
    try:
        with pytest.raises(SystemExit):
            with app.app_context():
                import_fixtures(password)
    finally:
        app.config["APP_ENV"] = "test"


def _csrf(client, path: str) -> str:
    return csrf_from(client.get(path).get_data(as_text=True))


def _ids(app, survey_id: int):
    with app.app_context():
        survey = db.session.get(Survey, survey_id)
        question = survey.questions[0]
        return question.id, [option.id for option in question.options]


def _answer(app, guest, token: str, option_indexes: list[int]):
    page = guest.get(f"/survey/{token}")
    html = page.get_data(as_text=True)
    with app.app_context():
        survey = db.session.scalar(select(Survey).where(Survey.public_token == token))
        data = {
            "csrf_token": csrf_from(html),
            "submission_key": re.search(r'name="submission_key" value="([^"]+)"', html).group(1),
        }
        for index, question in enumerate(survey.questions):
            option = question.options[option_indexes[index]]
            data[f"q_{question.id}"] = str(option.id)
    response = guest.post(f"/survey/{token}", data=data)
    assert response.status_code == 303, response.get_data(as_text=True)


def _nonce(app, guest) -> str:
    from itsdangerous import URLSafeTimedSerializer

    raw = guest.get_cookie(app.config["RESPONDENT_COOKIE_NAME"])
    serializer = URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="respondent-nonce")
    return serializer.loads(raw.value if hasattr(raw, "value") else raw)["n"]


def test_dashboard_surveys_collapse_like_responses(client):
    register(client, "author@example.com")
    create_draft(client, title="Список в кабинете", questions=[("Как вам площадь?", ["Хорошо", "Плохо"])])
    html = client.get("/dashboard").get_data(as_text=True)
    assert "Показать опросы (1)" in html
    assert "Скрыть опросы (1)" in html
    assert "Текущие опросы" in html
    assert "Развернуть все" in html
    assert "Свернуть все" in html
    assert "response-card" in html
    assert "Список в кабинете" in html
    assert "Черновик" in html
    assert 'class="button survey-open"' in html
    assert "Открыть опрос" in html
    assert "survey-responses.js" in html
