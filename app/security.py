import hashlib
import hmac
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hmac_hex(secret: str, value: str) -> str:
    return hmac.new(secret.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()


def cookie_secure(base_url: str, app_env: str) -> bool:
    return app_env == "production" or base_url.startswith("https://")


def safe_next(value: str | None) -> str | None:
    if not value:
        return None
    if not value.startswith("/") or value.startswith("//") or value.startswith("/\\"):
        return None
    if any(char in value for char in ("\\", "\r", "\n")):
        return None
    if "://" in value:
        return None
    return value
