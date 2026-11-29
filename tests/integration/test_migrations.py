import os

from app import create_app
from app.extensions import db
from cryptography.fernet import Fernet
from sqlalchemy import inspect, text
from tests.conftest import TEST_DATABASE_URL, ensure_database


def test_upgrade_from_previous_revision():
    url = TEST_DATABASE_URL.replace("/surveys_test", "/surveys_migrate")
    ensure_database(url)
    os.environ["APP_ENV"] = "test"
    application = create_app(
        {
            "APP_ENV": "test",
            "TESTING": True,
            "SECRET_KEY": "test-secret-key-not-for-production-use",
            "SQLALCHEMY_DATABASE_URI": url,
            "BASE_URL": "http://127.0.0.1:5000",
            "REDIS_URL": "redis://127.0.0.1:6379/15",
            "OUTBOX_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "RATELIMIT_ENABLED": False,
        }
    )
    from flask_migrate import downgrade, upgrade

    with application.app_context():
        downgrade(revision="base")
        upgrade(revision="0001_initial")
        names = set(inspect(db.engine).get_table_names())
        assert "surveys" in names
        assert "service_heartbeats" not in names
        upgrade()
        names = set(inspect(db.engine).get_table_names())
        assert "service_heartbeats" in names
        db.session.execute(text("SELECT 1"))
        db.session.remove()
        db.engine.dispose()
