from flask import current_app
from sqlalchemy import or_, select

from app.database.models import EmailOutbox, ServiceHeartbeat
from app.extensions import db
from app.notifications.crypto import decrypt_payload
from app.notifications.mailer import TokenNotSent, deliver
from app.notifications.outbox import backoff_delay, parse_expiry
from app.security import utcnow


def process_one() -> bool:
    now = utcnow()
    row = db.session.scalar(
        select(EmailOutbox)
        .where(
            EmailOutbox.status == "pending",
            EmailOutbox.next_attempt_at <= now,
            or_(EmailOutbox.locked_until.is_(None), EmailOutbox.locked_until < now),
        )
        .order_by(EmailOutbox.next_attempt_at, EmailOutbox.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if row is None:
        db.session.rollback()
        return False
    from datetime import timedelta

    row.locked_until = now + timedelta(minutes=2)
    outbox_id = row.id
    db.session.commit()

    row = db.session.get(EmailOutbox, outbox_id)
    if row is None or row.payload_encrypted is None:
        db.session.rollback()
        return False
    try:
        payload = decrypt_payload(row.payload_encrypted)
        if parse_expiry(payload["expires_at"]) <= utcnow():
            raise TokenNotSent()
        deliver(payload)
    except TokenNotSent:
        _finish_failure(row, expired=True)
        return True
    except Exception as exc:
        db.session.rollback()
        failed = db.session.get(EmailOutbox, outbox_id)
        if failed is None:
            return True
        failed.attempts += 1
        failed.locked_until = None
        if failed.attempts >= current_app.config["EMAIL_MAX_ATTEMPTS"]:
            failed.status = "failed"
            failed.payload_encrypted = None
            current_app.logger.error(
                "email_delivery_failed",
                extra={"event": "email_delivery_failed", "outbox_id": outbox_id, "error_type": type(exc).__name__},
            )
        else:
            failed.status = "pending"
            failed.next_attempt_at = utcnow() + backoff_delay(failed.attempts)
            current_app.logger.info(
                "email_delivery_retry",
                extra={"event": "email_delivery_retry", "outbox_id": outbox_id, "error_type": type(exc).__name__},
            )
        db.session.commit()
        return True
    row.status = "sent"
    row.sent_at = utcnow()
    row.payload_encrypted = None
    row.locked_until = None
    db.session.commit()
    return True


def _finish_failure(row: EmailOutbox, expired: bool) -> None:
    row.status = "failed"
    row.payload_encrypted = None
    row.locked_until = None
    current_app.logger.error(
        "email_not_sent",
        extra={
            "event": "email_delivery_failed",
            "outbox_id": row.id,
            "error_type": "expired_token" if expired else "delivery",
        },
    )
    db.session.commit()


def beat() -> None:
    now = utcnow()
    row = db.session.get(ServiceHeartbeat, "email-worker")
    if row is None:
        db.session.add(ServiceHeartbeat(name="email-worker", beat_at=now))
    else:
        row.beat_at = now
    db.session.commit()
