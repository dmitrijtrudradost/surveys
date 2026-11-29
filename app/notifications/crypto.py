import json

from cryptography.fernet import Fernet
from flask import current_app


def encrypt_payload(payload: dict) -> str:
    key = current_app.config["OUTBOX_ENCRYPTION_KEY"].encode("utf-8")
    token = Fernet(key).encrypt(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    return token.decode("ascii")


def decrypt_payload(payload: str) -> dict:
    key = current_app.config["OUTBOX_ENCRYPTION_KEY"].encode("utf-8")
    raw = Fernet(key).decrypt(payload.encode("ascii"))
    return json.loads(raw.decode("utf-8"))
