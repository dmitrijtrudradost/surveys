import time

from flask import current_app
from redis.exceptions import RedisError

from app.errors import RateLimitUnavailable
from app.operations.ratelimit import redis_client
from app.security import hmac_hex

FAILURES_BEFORE_LOCK = 5
IP_FAILURES_BEFORE_LOCK = 20
LOCK_SECONDS = (60, 120, 240, 480, 600)
LOCK_MEMORY_SECONDS = 24 * 60 * 60

_NOTE = """
local now = tonumber(ARGV[1])
local threshold = tonumber(ARGV[2])
local memory = tonumber(ARGV[3])
local failures = tonumber(redis.call('HGET', KEYS[1], 'failures') or '0')
local level = tonumber(redis.call('HGET', KEYS[1], 'level') or '0')
local locked_until = tonumber(redis.call('HGET', KEYS[1], 'locked_until') or '0')
if locked_until > now then
  return locked_until - now
end
failures = failures + 1
local retry = 0
if failures >= threshold then
  local durations = {60, 120, 240, 480, 600}
  local index = level + 1
  if index > #durations then
    index = #durations
  end
  retry = durations[index]
  locked_until = now + retry
  level = level + 1
  failures = 0
end
redis.call('HSET', KEYS[1], 'failures', failures, 'level', level, 'locked_until', locked_until)
redis.call('EXPIRE', KEYS[1], memory)
return retry
"""

_REMAINING = """
local now = tonumber(ARGV[1])
local locked_until = tonumber(redis.call('HGET', KEYS[1], 'locked_until') or '0')
if locked_until > now then
  return locked_until - now
end
return 0
"""


def wait_label(seconds: int) -> str:
    seconds = max(1, int(seconds))
    if seconds % 60 == 0:
        minutes = seconds // 60
        tail = minutes % 10
        hundreds = minutes % 100
        if tail == 1 and hundreds != 11:
            word = "минуту"
        elif tail in (2, 3, 4) and hundreds not in (12, 13, 14):
            word = "минуты"
        else:
            word = "минут"
        return f"{minutes} {word}"
    return f"{seconds} с"


def login_lock_remaining(email: str, ip: str, now: float | None = None) -> int:
    moment = time.time() if now is None else now
    try:
        client = redis_client()
        email_left = int(client.eval(_REMAINING, 1, _key("email", email), moment))
        ip_left = int(client.eval(_REMAINING, 1, _key("ip", ip), moment))
    except RedisError as exc:
        _unavailable(exc)
    return max(email_left, ip_left)


def note_login_failure(email: str, ip: str, now: float | None = None) -> None:
    moment = time.time() if now is None else now
    try:
        client = redis_client()
        client.eval(_NOTE, 1, _key("email", email), moment, FAILURES_BEFORE_LOCK, LOCK_MEMORY_SECONDS)
        client.eval(_NOTE, 1, _key("ip", ip), moment, IP_FAILURES_BEFORE_LOCK, LOCK_MEMORY_SECONDS)
    except RedisError as exc:
        _unavailable(exc)


def clear_login_lock(email: str) -> None:
    try:
        redis_client().delete(_key("email", email))
    except RedisError as exc:
        _unavailable(exc)


def _key(scope: str, identity: str) -> str:
    mac = hmac_hex(current_app.config["SECRET_KEY"], f"login-lock:{scope}:{identity}")
    return f"ll:{mac}"


def _unavailable(exc: RedisError) -> None:
    current_app.logger.error(
        "redis_unavailable",
        extra={"event": "login_lock", "error_type": type(exc).__name__},
    )
    raise RateLimitUnavailable() from exc
