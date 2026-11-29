"""Локальный pg_dump, шифрование Fernet и восстановление в отдельную базу."""

import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[2]
PG_BIN = Path(os.environ.get("PG_BIN", r"C:\Program Files\PostgreSQL\18\bin"))


def dump_database(database_url: str) -> bytes:
    env = os.environ.copy()
    command = [
        str(PG_BIN / "pg_dump.exe" if os.name == "nt" else "pg_dump"),
        "--format=custom",
        "--dbname",
        database_url.replace("postgresql+psycopg://", "postgresql://"),
    ]
    return subprocess.check_output(command, env=env)


def encrypt(payload: bytes, key: str) -> bytes:
    return Fernet(key.encode("utf-8")).encrypt(payload)


def decrypt(payload: bytes, key: str) -> bytes:
    return Fernet(key.encode("utf-8")).decrypt(payload)


def write_stamp(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")


def main() -> None:
    action = sys.argv[1]
    key = os.environ["BACKUP_ENCRYPTION_KEY"]
    target = Path(sys.argv[2])
    if action == "backup":
        raw = dump_database(os.environ["DATABASE_URL"])
        target.write_bytes(encrypt(raw, key))
        write_stamp(Path(os.environ["BACKUP_STAMP_PATH"]))
        print(target)
        return
    if action == "decrypt":
        Path(sys.argv[3]).write_bytes(decrypt(target.read_bytes(), key))
        return
    raise SystemExit("usage: backup.py backup FILE | decrypt FILE OUT")


if __name__ == "__main__":
    main()
