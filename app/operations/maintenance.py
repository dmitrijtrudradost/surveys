from datetime import timedelta

from sqlalchemy import delete

from app.database.models import AuthToken, EmailOutbox, Session
from app.extensions import db
from app.security import utcnow


def cleanup_expired() -> dict:
    now = utcnow()
    sessions = db.session.execute(delete(Session).where(Session.expires_at < now))
    tokens = db.session.execute(delete(AuthToken).where(AuthToken.expires_at < now - timedelta(days=7)))
    mail = db.session.execute(
        delete(EmailOutbox).where(
            EmailOutbox.status.in_(("sent", "failed")),
            EmailOutbox.created_at < now - timedelta(days=7),
        )
    )
    db.session.commit()
    return {
        "sessions": sessions.rowcount or 0,
        "auth_tokens": tokens.rowcount or 0,
        "email_outbox": mail.rowcount or 0,
    }
