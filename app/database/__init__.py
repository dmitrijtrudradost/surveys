"""Модели импортируются пакетом database, чтобы метаданные были зарегистрированы."""

from app.database.models import (  # noqa: F401
    Answer,
    AuthToken,
    EmailOutbox,
    FixtureLink,
    Option,
    Question,
    ServiceHeartbeat,
    Session,
    Submission,
    Survey,
    User,
)
