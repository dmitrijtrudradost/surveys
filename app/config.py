import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def load_local_env() -> None:
    """Читает .env через python-dotenv. Уже заданные переменные не перезаписываются, в тестах файл не читается."""
    if "pytest" in sys.modules:
        return
    load_dotenv(ROOT / ".env", override=False)


class BaseConfig:
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 256 * 1024
    SESSION_COOKIE_NAME = "csrf_session"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    WTF_CSRF_TIME_LIMIT = 60 * 60 * 24
    WTF_CSRF_SSL_STRICT = False
    AUTHOR_COOKIE_NAME = "author_session"
    RESPONDENT_COOKIE_NAME = "respondent_form"
    SESSION_DAYS = 7
    VERIFY_EMAIL_HOURS = 24
    RESET_PASSWORD_MINUTES = 30
    FORM_MAX_AGE_SECONDS = 60 * 60 * 24
    RATELIMIT_ENABLED = True
    EMAIL_BACKOFF_SECONDS = [60, 300, 900, 3600]
    EMAIL_MAX_ATTEMPTS = 5
    DEMO_EMAIL = "demo-author@surveys.local"
    JSON_AS_ASCII = False
    SECRET_KEY = ""
    SQLALCHEMY_DATABASE_URI = ""
    BASE_URL = "http://127.0.0.1:5000"
    REDIS_URL = "redis://127.0.0.1:6379/0"
    OUTBOX_ENCRYPTION_KEY = ""
    SMTP_HOST = "127.0.0.1"
    SMTP_PORT = 1025
    SMTP_USERNAME = ""
    SMTP_PASSWORD = ""
    SMTP_USE_TLS = False
    SMTP_FROM = "noreply@localhost"
    APP_ENV = "development"
    TRUST_PROXY = False
    LOG_LEVEL = "INFO"
    BACKUP_STAMP_PATH = ""
    TLS_CERT_PATH = ""
    ALERT_WEBHOOK_URL = ""
    ADMIN_EMAIL = ""
    ADMIN_PASSWORD = ""
    SESSION_COOKIE_SECURE = False
    DEBUG = False
    TESTING = False


class DevelopmentConfig(BaseConfig):
    APP_ENV = "development"
    TEMPLATES_AUTO_RELOAD = True


class StagingConfig(BaseConfig):
    APP_ENV = "staging"


class ProductionConfig(BaseConfig):
    APP_ENV = "production"
    SESSION_COOKIE_SECURE = True
    WTF_CSRF_SSL_STRICT = True


class TestConfig(BaseConfig):
    APP_ENV = "test"
    TESTING = True
    EMAIL_BACKOFF_SECONDS = [0, 0, 0, 0]


CONFIGS = {
    "development": DevelopmentConfig,
    "staging": StagingConfig,
    "production": ProductionConfig,
    "test": TestConfig,
}


def apply_environment(app) -> None:
    load_local_env()
    env_name = os.environ.get("APP_ENV", app.config.get("APP_ENV", "development"))
    if env_name not in CONFIGS:
        raise RuntimeError(f"Неизвестное окружение APP_ENV={env_name}")
    app.config.from_object(CONFIGS[env_name])
    string_map = {
        "SECRET_KEY": "SECRET_KEY",
        "DATABASE_URL": "SQLALCHEMY_DATABASE_URI",
        "BASE_URL": "BASE_URL",
        "REDIS_URL": "REDIS_URL",
        "OUTBOX_ENCRYPTION_KEY": "OUTBOX_ENCRYPTION_KEY",
        "SMTP_HOST": "SMTP_HOST",
        "SMTP_USERNAME": "SMTP_USERNAME",
        "SMTP_PASSWORD": "SMTP_PASSWORD",
        "SMTP_FROM": "SMTP_FROM",
        "LOG_LEVEL": "LOG_LEVEL",
        "BACKUP_STAMP_PATH": "BACKUP_STAMP_PATH",
        "TLS_CERT_PATH": "TLS_CERT_PATH",
        "ALERT_WEBHOOK_URL": "ALERT_WEBHOOK_URL",
        "ADMIN_EMAIL": "ADMIN_EMAIL",
        "ADMIN_PASSWORD": "ADMIN_PASSWORD",
    }
    for env_key, config_key in string_map.items():
        if os.environ.get(env_key, "") != "":
            app.config[config_key] = os.environ[env_key]
    if os.environ.get("SMTP_PORT"):
        app.config["SMTP_PORT"] = int(os.environ["SMTP_PORT"])
    if os.environ.get("SMTP_USE_TLS"):
        app.config["SMTP_USE_TLS"] = os.environ["SMTP_USE_TLS"] == "1"
    if os.environ.get("TRUST_PROXY"):
        app.config["TRUST_PROXY"] = os.environ["TRUST_PROXY"] == "1"
    app.config["APP_ENV"] = env_name
    app.config["BASE_URL"] = str(app.config["BASE_URL"]).rstrip("/")
    app.config["SESSION_COOKIE_SECURE"] = (
        env_name == "production" or str(app.config["BASE_URL"]).startswith("https://")
    )


def validate_config(app) -> None:
    missing = [
        name
        for name in ("SECRET_KEY", "SQLALCHEMY_DATABASE_URI", "OUTBOX_ENCRYPTION_KEY", "BASE_URL", "REDIS_URL")
        if not app.config.get(name)
    ]
    if missing:
        raise RuntimeError("Не заданы обязательные настройки: " + ", ".join(missing))
    if len(app.config["SECRET_KEY"]) < 16:
        raise RuntimeError("SECRET_KEY должен содержать не меньше 16 символов.")
    database_url = app.config["SQLALCHEMY_DATABASE_URI"]
    if not database_url.startswith("postgresql"):
        raise RuntimeError("DATABASE_URL должен указывать на PostgreSQL.")
    from cryptography.fernet import Fernet

    try:
        Fernet(app.config["OUTBOX_ENCRYPTION_KEY"].encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise RuntimeError("OUTBOX_ENCRYPTION_KEY должен быть ключом Fernet.") from exc
    if app.config["APP_ENV"] == "production":
        app.debug = False
        app.config["DEBUG"] = False
        if not str(app.config["BASE_URL"]).startswith("https://"):
            raise RuntimeError("В production BASE_URL должен начинаться с https://.")
