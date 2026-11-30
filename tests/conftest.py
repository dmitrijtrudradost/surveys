import os
import re
import zlib
from pathlib import Path

import pytest
from app import create_app
from app.extensions import db
from app.operations.ratelimit import redis_client
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, delete, text
from sqlalchemy.engine.url import make_url

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://surveys@127.0.0.1:5433/surveys_test",
)
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:6379/15")
PASSWORD = "correct-horse-battery"
os.environ.setdefault("FLASK_SKIP_DOTENV", "1")


def ensure_database(url: str) -> None:
    parsed = make_url(url)
    admin = parsed.set(database="postgres")
    engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"),
                {"name": parsed.database},
            ).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    finally:
        engine.dispose()


@pytest.fixture(scope="session")
def app():
    ensure_database(TEST_DATABASE_URL)
    os.environ["APP_ENV"] = "test"
    application = create_app(
        {
            "APP_ENV": "test",
            "TESTING": True,
            "SECRET_KEY": "test-secret-key-not-for-production-use",
            "SQLALCHEMY_DATABASE_URI": TEST_DATABASE_URL,
            "BASE_URL": "http://127.0.0.1:5000",
            "REDIS_URL": TEST_REDIS_URL,
            "OUTBOX_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "RATELIMIT_ENABLED": True,
            "EMAIL_BACKOFF_SECONDS": [0, 0, 0, 0],
            "WTF_CSRF_ENABLED": True,
            "PROPAGATE_EXCEPTIONS": True,
        }
    )
    from flask_migrate import upgrade

    with application.app_context():
        upgrade()
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app, request):
    test_client = app.test_client()
    number = zlib.crc32(request.node.nodeid.encode())
    test_client.environ_base["REMOTE_ADDR"] = f"10.{(number >> 16) & 255}.{(number >> 8) & 255}.{number & 255 or 1}"
    return test_client


def csrf_from(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, html[:500]
    return match.group(1)


def _truncate(app) -> None:
    with app.app_context():
        for table in reversed(db.metadata.sorted_tables):
            db.session.execute(delete(table))
        db.session.commit()


def _flush_redis(app) -> None:
    with app.app_context():
        redis_client().flushdb()


def register(client, email: str, password: str = PASSWORD):
    page = client.get("/auth/register")
    response = client.post(
        "/auth/register",
        data={
            "csrf_token": csrf_from(page.get_data(as_text=True)),
            "email": email,
            "password": password,
            "password_confirm": password,
        },
        follow_redirects=True,
    )
    return response


def login(client, email: str, password: str = PASSWORD):
    page = client.get("/auth/login")
    return client.post(
        "/auth/login",
        data={
            "csrf_token": csrf_from(page.get_data(as_text=True)),
            "email": email,
            "password": password,
        },
        follow_redirects=True,
    )


def verification_path(app) -> str:
    from app.database.models import EmailOutbox
    from app.notifications.crypto import decrypt_payload
    from sqlalchemy import select

    with app.app_context():
        row = db.session.scalar(select(EmailOutbox).order_by(EmailOutbox.id.desc()))
        payload = decrypt_payload(row.payload_encrypted)
    match = re.search(r"https?://[^/\s]+(/auth/\S+)", payload["body"])
    assert match
    return match.group(1).strip()


def confirm_link(client, path: str):
    page = client.get(path)
    return client.post(path, data={"csrf_token": csrf_from(page.get_data(as_text=True))}, follow_redirects=True)


def survey_payload(page_html: str, title: str, questions: list[tuple[str, list[str]]], description: str = "Описание") -> dict:
    data = {
        "csrf_token": csrf_from(page_html),
        "title": title,
        "description": description,
        "question_count": str(len(questions)),
    }
    for index, (question_text, options) in enumerate(questions):
        data[f"question_text_{index}"] = question_text
        data[f"option_count_{index}"] = str(len(options))
        for option_index, option in enumerate(options):
            data[f"option_text_{index}_{option_index}"] = option
    return data


def create_draft(client, title: str = "Городской опрос", questions=None):
    questions = questions or [("Как вам площадь?", ["Хорошо", "Плохо"])]
    page = client.get("/surveys/new")
    assert page.status_code == 200
    response = client.post("/surveys/new", data=survey_payload(page.get_data(as_text=True), title, questions))
    assert response.status_code in {302, 303}
    return response.headers["Location"]


FIXTURE_PATH = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "03-test-surveys.json"
