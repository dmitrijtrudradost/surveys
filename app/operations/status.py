import json
import shutil
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.backends import default_backend
from flask import current_app
from redis.exceptions import RedisError
from sqlalchemy import func, select, text

from app.database.models import EmailOutbox, ServiceHeartbeat
from app.extensions import db
from app.operations.ratelimit import redis_client
from app.security import utcnow


def readiness() -> bool:
    try:
        db.session.execute(text("SELECT 1"))
        redis_client().ping()
        return True
    except Exception as exc:
        current_app.logger.error(
            "readiness_failed",
            extra={"event": "health", "error_type": type(exc).__name__},
        )
        db.session.rollback()
        return False


def collect_status() -> dict:
    now = utcnow()
    pending = int(
        db.session.scalar(
            select(func.count()).select_from(EmailOutbox).where(EmailOutbox.status == "pending")
        )
        or 0
    )
    oldest = db.session.scalar(
        select(func.min(EmailOutbox.created_at)).where(EmailOutbox.status == "pending")
    )
    heartbeat = db.session.get(ServiceHeartbeat, "email-worker")
    usage = shutil.disk_usage(Path(current_app.root_path))
    redis_ok = True
    try:
        redis_client().ping()
    except RedisError:
        redis_ok = False
    return {
        "pending_email": pending,
        "oldest_pending_age_seconds": None if oldest is None else int((now - oldest).total_seconds()),
        "worker_heartbeat_age_seconds": None
        if heartbeat is None
        else int((now - heartbeat.beat_at).total_seconds()),
        "disk_free_bytes": usage.free,
        "backup_age_seconds": _backup_age(now),
        "tls_days_remaining": _tls_days(now),
        "redis": "ok" if redis_ok else "down",
        "database": "ok",
    }


def notify_if_configured(status: dict) -> None:
    url = current_app.config.get("ALERT_WEBHOOK_URL") or ""
    if not url:
        return
    problems = []
    if status["redis"] != "ok":
        problems.append("redis")
    if status["pending_email"] and (status["oldest_pending_age_seconds"] or 0) > 900:
        problems.append("pending_email")
    if status["worker_heartbeat_age_seconds"] is None or status["worker_heartbeat_age_seconds"] > 120:
        problems.append("worker_heartbeat")
    if status["backup_age_seconds"] is None or status["backup_age_seconds"] > 86400 * 2:
        problems.append("backup")
    if status["disk_free_bytes"] < 1024 * 1024 * 1024:
        problems.append("disk")
    if status["tls_days_remaining"] is not None and status["tls_days_remaining"] < 14:
        problems.append("tls")
    if not problems:
        return
    body = json.dumps({"source": "surveys-ops", "problems": problems}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=5).read()


def _backup_age(now: datetime) -> int | None:
    path = current_app.config.get("BACKUP_STAMP_PATH") or ""
    if not path or not Path(path).is_file():
        return None
    stamp = Path(path).read_text(encoding="utf-8").strip()
    try:
        moment = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return int((now - moment).total_seconds())


def _tls_days(now: datetime) -> int | None:
    path = current_app.config.get("TLS_CERT_PATH") or ""
    if not path or not Path(path).is_file():
        return None
    certificate = x509.load_pem_x509_certificate(Path(path).read_bytes(), default_backend())
    expires = certificate.not_valid_after_utc
    return int((expires - now).total_seconds() // 86400)
