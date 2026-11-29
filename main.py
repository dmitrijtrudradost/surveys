"""Локальный запуск Redis, сайта и worker писем в одном окне консоли.

PostgreSQL этот файл не стартует: служба базы должна уже слушать адрес из DATABASE_URL.
В production сервер разработки не запускается.
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from dotenv import dotenv_values, load_dotenv

ROOT = Path(__file__).resolve().parent
REDIS_DIR = ROOT / ".local" / "redis"


def _endpoint(url: str, default_host: str, default_port: int) -> tuple[str, int]:
    parsed = urlparse(url)
    return parsed.hostname or default_host, parsed.port or default_port


def _listening(host: str, port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((host, port)) == 0


def _spawn(args: list[str], cwd: Path) -> subprocess.Popen:
    return subprocess.Popen(args, cwd=cwd)


def _stop(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _setting(file_env: dict[str, str | None], name: str, fallback: str) -> str:
    raw = file_env.get(name)
    if raw is not None and raw.strip():
        return raw.strip()
    return os.environ.get(name, fallback).strip()


def main() -> int:
    load_dotenv(ROOT / ".env", override=False)
    file_env = dotenv_values(ROOT / ".env")
    if os.environ.get("APP_ENV") == "production":
        print("main.py запускает сервер разработки. В production используйте Gunicorn и отдельный worker.")
        return 1

    db_host, db_port = _endpoint(os.environ.get("DATABASE_URL", ""), "127.0.0.1", 5432)
    if not _listening(db_host, db_port):
        print(f"PostgreSQL не отвечает на {db_host}:{db_port}. Запустите службу базы и повторите.")
        return 1

    redis_host, redis_port = _endpoint(os.environ.get("REDIS_URL", ""), "127.0.0.1", 6379)
    # flask run сам FLASK_RUN_HOST не читает и без --host остаётся на 127.0.0.1.
    # Значение берётся из файла, чтобы старая переменная в окне терминала его не перекрыла.
    web_host = _setting(file_env, "FLASK_RUN_HOST", "127.0.0.1")
    web_port = int(_setting(file_env, "FLASK_RUN_PORT", "5000"))
    os.environ["FLASK_RUN_HOST"] = web_host
    os.environ["FLASK_RUN_PORT"] = str(web_port)
    probe_host = "127.0.0.1" if web_host in {"0.0.0.0", "::"} else web_host
    if _listening(probe_host, web_port):
        print(f"Порт {probe_host}:{web_port} уже занят. Остановите прежний сайт и повторите.")
        return 1

    python = sys.executable
    redis = None
    worker = None
    web = None
    try:
        if _listening(redis_host, redis_port):
            print(f"Redis уже слушает {redis_host}:{redis_port}")
        else:
            server = REDIS_DIR / "redis-server.exe"
            config = REDIS_DIR / "redis.windows.conf"
            if not server.is_file():
                print(f"Redis не запущен, а файла {server} нет.")
                return 1
            print("Запуск Redis")
            redis = _spawn([str(server), str(config)], REDIS_DIR)
            for _ in range(25):
                if _listening(redis_host, redis_port):
                    break
                if redis.poll() is not None:
                    print("Redis завершился, не открыв порт.")
                    return 1
                time.sleep(0.2)
            else:
                print(f"Redis не открыл {redis_host}:{redis_port}.")
                return 1

        print("Запуск email-worker")
        worker = _spawn([python, "-m", "flask", "--app", "wsgi", "email-worker"], ROOT)
        print(f"Запуск сайта на {web_host}:{web_port}. Остановка: Ctrl+C")
        web = _spawn(
            [python, "-m", "flask", "--app", "wsgi", "run", "--host", web_host, "--port", str(web_port)],
            ROOT,
        )
        return web.wait()
    except KeyboardInterrupt:
        print("Остановка")
        return 0
    finally:
        _stop(web)
        _stop(worker)
        _stop(redis)


if __name__ == "__main__":
    raise SystemExit(main())
