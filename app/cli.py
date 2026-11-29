import os
import sys
import time

import click
from flask import current_app

from app.operations.maintenance import cleanup_expired
from app.operations.status import collect_status, notify_if_configured
from app.seed import import_fixtures


def register_cli(app) -> None:
    @app.cli.command("seed-demo")
    def seed_demo() -> None:
        """Импортирует пять демонстрационных опросов. В production команда запрещена."""
        password = os.environ.get("DEMO_AUTHOR_PASSWORD", "")
        if not password:
            if sys.stdin.isatty():
                password = click.prompt("Пароль демо-автора", hide_input=True)
            else:
                raise SystemExit("Задайте DEMO_AUTHOR_PASSWORD. Пароль не хранится в репозитории.")
        surveys = import_fixtures(password)
        click.echo(f"Демо-автор: {current_app.config['DEMO_EMAIL']}")
        for survey in surveys:
            click.echo(survey["url"])

    @app.cli.command("email-worker")
    def email_worker() -> None:
        """Доставляет письма из outbox. Тот же образ, отдельная команда."""
        from app.notifications.worker import beat, process_one

        click.echo("email-worker запущен")
        while True:
            try:
                worked = process_one()
                beat()
            except Exception as exc:
                from app.extensions import db

                db.session.rollback()
                current_app.logger.error(
                    "email_worker_error",
                    extra={"event": "email_worker_error", "error_type": type(exc).__name__},
                )
                worked = False
            time.sleep(0.2 if worked else 2)

    @app.cli.command("cleanup")
    def cleanup() -> None:
        """Удаляет истёкшие сессии, старые токены и метаданные писем."""
        result = cleanup_expired()
        click.echo(
            f"sessions={result['sessions']} auth_tokens={result['auth_tokens']} email_outbox={result['email_outbox']}"
        )

    @app.cli.command("ops-check")
    @click.option("--notify", is_flag=True, help="Отправить сигнал только если задан ALERT_WEBHOOK_URL")
    def ops_check(notify: bool) -> None:
        """Печатает состояние очереди, heartbeat, диска, backup и TLS."""
        status = collect_status()
        click.echo(json_dumps(status))
        if notify:
            notify_if_configured(status)


def json_dumps(payload: dict) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False)
