from app.database.models import Survey, User
from app.extensions import db
from app.operations.lockout import login_lock_remaining, note_login_failure
from sqlalchemy import func, select
from tests.conftest import PASSWORD, csrf_from, login, register


def test_administrator_adds_and_deletes_users(client, app):
    from app.admin.services import ensure_administrator

    with app.app_context():
        assert ensure_administrator("administrator@surveys.local", "admin-password-1") in {"created", "exists", "promoted"}
    home = login(client, "administrator@surveys.local", "admin-password-1")
    assert "Пользователи" in home.get_data(as_text=True)
    page = client.get("/admin/users")
    html = page.get_data(as_text=True)
    assert page.status_code == 200
    assert "Добавить пользователя" in html
    created = client.post(
        "/admin/users",
        data={
            "csrf_token": csrf_from(html),
            "email": "new-author@example.com",
            "password": "fresh-author-pass",
            "password_confirm": "fresh-author-pass",
        },
    )
    assert created.status_code == 302
    with app.app_context():
        created_user = db.session.scalar(select(User).where(User.email_normalized == "new-author@example.com"))
        assert created_user.email_verified_at is not None
        assert created_user.is_admin is False
        created_id = created_user.id
        admin = db.session.scalar(select(User).where(User.email_normalized == "administrator@surveys.local"))
        admin_id = admin.id
    removed = client.post(
        f"/admin/users/{created_id}/delete",
        data={"csrf_token": csrf_from(client.get("/admin/users").get_data(as_text=True)), "confirm": "yes"},
    )
    assert removed.status_code == 302
    with app.app_context():
        assert db.session.get(User, created_id) is None
    refused = client.post(
        f"/admin/users/{admin_id}/delete",
        data={"csrf_token": csrf_from(client.get("/admin/users").get_data(as_text=True)), "confirm": "yes"},
    )
    assert refused.status_code == 400
    assert "Свой аккаунт" in refused.get_data(as_text=True)

    outsider = app.test_client()
    register(outsider, "plain-author@example.com", PASSWORD)
    denied = outsider.get("/admin/users")
    assert denied.status_code == 404
    assert "Пользователи" not in outsider.get("/dashboard").get_data(as_text=True)
    entered = login(app.test_client(), "new-author@example.com", "fresh-author-pass")
    assert entered.status_code == 200
    assert "Неверный email или пароль" in entered.get_data(as_text=True)


def test_deleted_user_surveys_go_away(client, app):
    from app.admin.services import ensure_administrator
    from tests.conftest import confirm_link, create_draft, verification_path

    register(client, "owner@example.com")
    confirm_link(client, verification_path(app))
    create_draft(client, title="Опрос автора")
    with app.app_context():
        ensure_administrator("administrator@surveys.local", "admin-password-1")
        owner = db.session.scalar(select(User).where(User.email_normalized == "owner@example.com"))
        owner_id = owner.id
        assert db.session.scalar(select(func.count()).select_from(Survey).where(Survey.owner_id == owner_id)) == 1
    admin = app.test_client()
    login(admin, "administrator@surveys.local", "admin-password-1")
    deleted = admin.post(
        f"/admin/users/{owner_id}/delete",
        data={"csrf_token": csrf_from(admin.get("/admin/users").get_data(as_text=True)), "confirm": "yes"},
    )
    assert deleted.status_code == 302
    with app.app_context():
        assert db.session.get(User, owner_id) is None
        assert db.session.scalar(select(func.count()).select_from(Survey).where(Survey.owner_id == owner_id)) == 0


def test_login_lock_grows_until_ten_minutes(app):
    email = "locked-person@example.com"
    ip = "203.0.113.44"
    moment = 1_700_000_000.0
    with app.app_context():
        for _ in range(5):
            note_login_failure(email, ip, moment)
        assert login_lock_remaining(email, ip, moment) == 60
        moment += 61
        assert login_lock_remaining(email, ip, moment) == 0
        for duration in (120, 240, 480, 600, 600):
            for _ in range(5):
                note_login_failure(email, ip, moment)
            assert login_lock_remaining(email, ip, moment) == duration
            moment += duration + 1
            assert login_lock_remaining(email, ip, moment) == 0
