from flask import current_app, request
from redis import Redis
from redis.exceptions import RedisError

from app.errors import RateLimited, RateLimitUnavailable
from app.security import hmac_hex

LIMITS = {
    "login_ip_email": (5, 60),
    "login_ip": (30, 60),
    "register_ip": (5, 3600),
    "register_email": (3, 3600),
    "reset_ip": (5, 3600),
    "reset_email": (3, 3600),
    "password_ip": (5, 3600),
    "password_user": (5, 3600),
    "resend_ip": (5, 3600),
    "resend_email": (3, 3600),
    "submit_ip_survey": (30, 60),
}


def client_ip() -> str:
    return request.remote_addr or "unknown"


def redis_client() -> Redis:
    url = current_app.config["REDIS_URL"]
    cached = current_app.extensions.get("redis_client")
    if cached is not None and current_app.extensions.get("redis_url") == url:
        return cached
    client = Redis.from_url(url, socket_connect_timeout=0.3, socket_timeout=0.3, decode_responses=True)
    current_app.extensions["redis_client"] = client
    current_app.extensions["redis_url"] = url
    return client


def enforce(checks: list[tuple[str, str]]) -> None:
    if not current_app.config.get("RATELIMIT_ENABLED", True):
        return
    try:
        client = redis_client()
        for bucket, identity in checks:
            limit, window = LIMITS[bucket]
            _hit(client, bucket, identity, limit, window)
    except RateLimited:
        raise
    except RedisError as exc:
        current_app.logger.error(
            "redis_unavailable",
            extra={"event": "rate_limit", "error_type": type(exc).__name__},
        )
        raise RateLimitUnavailable() from exc


def _hit(client: Redis, bucket: str, identity: str, limit: int, window: int) -> None:
    mac = hmac_hex(current_app.config["SECRET_KEY"], f"{bucket}:{identity}")
    key = f"rl:{mac}"
    count = int(client.incr(key))
    ttl = int(client.ttl(key))
    if count == 1 or ttl < 0:
        client.expire(key, window)
    if count > limit:
        raise RateLimited(window)
