import json
import logging
import re
import traceback
from datetime import datetime, timezone

from flask import g, request


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "event", "method", "route", "status", "duration_ms", "error_type", "outbox_id"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info and record.exc_info[1] is not None:
            payload["error"] = _public_error(record.exc_info[1])
            frames = traceback.extract_tb(record.exc_info[2])
            payload["where"] = [f"{frame.name}:{frame.lineno}" for frame in frames[-6:]]
        return json.dumps(payload, ensure_ascii=False)


def _public_error(error: BaseException) -> str:
    text = re.sub(r"://[^@\s/]+@", "://***@", str(error))
    return text[:300]


def configure_logging(app) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    app.logger.handlers.clear()
    app.logger.addHandler(handler)
    app.logger.setLevel(app.config.get("LOG_LEVEL", "INFO"))
    app.logger.propagate = True
    logging.getLogger("werkzeug").setLevel(logging.ERROR)


def bind_request() -> None:
    import time
    import uuid

    supplied = request.headers.get("X-Request-ID", "")
    if supplied and len(supplied) <= 64 and supplied.replace("-", "").replace("_", "").isalnum():
        g.request_id = supplied
    else:
        g.request_id = uuid.uuid4().hex
    g.started = time.perf_counter()


def log_response(response):
    from flask import current_app

    if request.path.startswith("/health/"):
        response.headers["X-Request-ID"] = getattr(g, "request_id", "")
        return response
    duration = round((time_now() - getattr(g, "started", time_now())) * 1000, 2)
    route = request.url_rule.rule if request.url_rule is not None else "unmatched"
    current_app.logger.info(
        "request",
        extra={
            "event": "http",
            "request_id": getattr(g, "request_id", ""),
            "method": request.method,
            "route": route,
            "status": response.status_code,
            "duration_ms": duration,
        },
    )
    response.headers["X-Request-ID"] = getattr(g, "request_id", "")
    return response


def time_now() -> float:
    import time

    return time.perf_counter()
