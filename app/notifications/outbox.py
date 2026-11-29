import secrets
from collections.abc import Callable
from datetime import datetime, timedelta

from flask import current_app

from app.database.models import AuthToken, EmailOutbox, User
from app.extensions import db
from app.notifications.crypto import encrypt_payload
from app.security import sha256_text, utcnow


def enqueue_email(
    user: User,
    kind: str,
    subject: str,
    body_builder: Callable[[str], str],
    ttl: timedelta,
) -> None:
    raw = secrets.token_urlsafe(32)
    expires_at = utcnow() + ttl
    db.session.add(
        AuthToken(
            user_id=user.id,
            token_hash=sha256_text(raw),
            purpose=kind,
            expires_at=expires_at,
        )
    )
    payload = {
        "to": user.email_normalized,
        "subject": subject,
        "body": body_builder(raw),
        "expires_at": expires_at.isoformat(),
    }
    db.session.add(
        EmailOutbox(
            user_id=user.id,
            kind=kind,
            payload_encrypted=encrypt_payload(payload),
            status="pending",
            attempts=0,
            next_attempt_at=utcnow(),
            created_at=utcnow(),
        )
    )


def backoff_delay(attempts: int) -> timedelta:
    schedule = current_app.config["EMAIL_BACKOFF_SECONDS"]
    index = min(max(attempts - 1, 0), len(schedule) - 1)
    return timedelta(seconds=int(schedule[index]))


def parse_expiry(value: str) -> datetime:
    return datetime.fromisoformat(value)
