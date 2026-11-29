import re
import secrets
from datetime import timedelta

from flask import current_app, g, request
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from app.database.models import AuthToken, Session, User
from app.extensions import db
from app.notifications.outbox import enqueue_email
from app.security import sha256_text, utcnow

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)
_DUMMY_HASH = None


def normalize_email(value: str) -> str:
    return value.strip().lower()


def email_error(value: str) -> str | None:
    normalized = normalize_email(value)
    if not normalized or len(normalized) > 254 or EMAIL_RE.fullmatch(normalized) is None:
        return "Укажите корректный email."
    return None


def password_error(password: str, confirmation: str | None = None) -> str | None:
    if not isinstance(password, str) or len(password) < 12 or len(password) > 128:
        return "Пароль должен содержать от 12 до 128 символов."
    if confirmation is not None and password != confirmation:
        return "Пароль и подтверждение не совпадают."
    return None


def _dummy_hash() -> str:
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = generate_password_hash("timing-placeholder-not-a-password")
    return _DUMMY_HASH


def find_user_by_email(email_normalized: str) -> User | None:
    return db.session.scalar(select(User).where(User.email_normalized == email_normalized))


def register_user(email: str, password: str) -> tuple[User | None, str | None]:
    normalized = normalize_email(email)
    message = email_error(email) or password_error(password)
    if message:
        return None, message
    if find_user_by_email(normalized) is not None:
        return None, "Учётная запись с таким email уже есть."
    user = User(
        email_normalized=normalized,
        password_hash=generate_password_hash(password),
        created_at=utcnow(),
    )
    db.session.add(user)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return None, "Учётная запись с таким email уже есть."
    enqueue_email(
        user,
        "verify_email",
        "Подтверждение email",
        _verification_body,
        timedelta(hours=current_app.config["VERIFY_EMAIL_HOURS"]),
    )
    raw_session = _insert_session(user)
    db.session.commit()
    return user, raw_session


def authenticate(email: str, password: str) -> tuple[User | None, str | None]:
    normalized = normalize_email(email)
    user = find_user_by_email(normalized) if email_error(email) is None else None
    password_hash = user.password_hash if user is not None else _dummy_hash()
    if user is None or not check_password_hash(password_hash, password):
        return None, "Неверный email или пароль."
    _delete_presented_session(user.id)
    raw_session = _insert_session(user)
    db.session.commit()
    return user, raw_session


def logout_current() -> None:
    row = g.get("auth_session")
    if row is not None:
        db.session.delete(row)
        db.session.commit()


def load_current_user() -> None:
    g.user = None
    g.auth_session = None
    raw = request.cookies.get(current_app.config["AUTHOR_COOKIE_NAME"])
    if not raw:
        return
    row = db.session.scalar(select(Session).where(Session.token_hash == sha256_text(raw)))
    if row is None or row.expires_at <= utcnow():
        return
    g.auth_session = row
    g.user = db.session.get(User, row.user_id)


def _insert_session(user: User) -> str:
    raw = secrets.token_urlsafe(32)
    db.session.add(
        Session(
            user_id=user.id,
            token_hash=sha256_text(raw),
            expires_at=utcnow() + timedelta(days=current_app.config["SESSION_DAYS"]),
            created_at=utcnow(),
        )
    )
    return raw


def _delete_presented_session(user_id: int) -> None:
    raw = request.cookies.get(current_app.config["AUTHOR_COOKIE_NAME"], "")
    if not raw:
        return
    row = db.session.scalar(select(Session).where(Session.token_hash == sha256_text(raw)))
    if row is not None and row.user_id == user_id:
        db.session.delete(row)


def _verification_body(raw_token: str) -> str:
    url = f"{current_app.config['BASE_URL']}/auth/verify/{raw_token}"
    return (
        "Подтвердите адрес электронной почты. Откройте ссылку и нажмите кнопку. "
        "Ссылка действует 24 часа и сработает только после подтверждения.\n"
        f"{url}\n"
    )


def _reset_body(raw_token: str) -> str:
    url = f"{current_app.config['BASE_URL']}/auth/reset/{raw_token}"
    return (
        "Чтобы задать новый пароль, откройте ссылку и отправьте форму. "
        "Ссылка действует 30 минут. Если вы не запрашивали сброс, проигнорируйте письмо.\n"
        f"{url}\n"
    )


def resend_verification(user: User) -> None:
    if user.email_verified_at is not None:
        return
    enqueue_email(
        user,
        "verify_email",
        "Подтверждение email",
        _verification_body,
        timedelta(hours=current_app.config["VERIFY_EMAIL_HOURS"]),
    )
    db.session.commit()


def request_password_reset(email: str) -> None:
    if email_error(email) is not None:
        return
    user = find_user_by_email(normalize_email(email))
    if user is None:
        return
    enqueue_email(
        user,
        "reset_password",
        "Сброс пароля",
        _reset_body,
        timedelta(minutes=current_app.config["RESET_PASSWORD_MINUTES"]),
    )
    db.session.commit()


def peek_token(raw: str, purpose: str) -> bool:
    row = _token_row(raw)
    return _token_usable(row, purpose)


def consume_verification(raw: str) -> bool:
    row = _lock_token(raw)
    if not _token_usable(row, "verify_email"):
        db.session.rollback()
        return False
    user = db.session.get(User, row.user_id)
    row.used_at = utcnow()
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    db.session.commit()
    return True


def change_password(
    user: User,
    current: str,
    new: str,
    confirmation: str,
    keep_session_id: int | None,
) -> str | None:
    if not check_password_hash(user.password_hash, current):
        return "Неверный пароль."
    message = password_error(new, confirmation)
    if message:
        return message
    if check_password_hash(user.password_hash, new):
        return "Новый пароль совпадает с текущим."
    user.password_hash = generate_password_hash(new)
    query = delete(Session).where(Session.user_id == user.id)
    if keep_session_id is not None:
        query = query.where(Session.id != keep_session_id)
    db.session.execute(query)
    db.session.commit()
    return None


def consume_password_reset(raw: str, password: str, confirmation: str | None = None) -> str | None:
    message = password_error(password, confirmation)
    if message:
        return message
    row = _lock_token(raw)
    if not _token_usable(row, "reset_password"):
        db.session.rollback()
        return "Ссылка недействительна или устарела."
    user = db.session.get(User, row.user_id)
    user.password_hash = generate_password_hash(password)
    row.used_at = utcnow()
    db.session.execute(delete(Session).where(Session.user_id == user.id))
    db.session.commit()
    return None


def delete_account(user: User, password: str) -> str | None:
    if not check_password_hash(user.password_hash, password):
        return "Неверный пароль."
    user_id = user.id
    db.session.execute(delete(User).where(User.id == user_id))
    db.session.commit()
    return None


def _token_row(raw: str) -> AuthToken | None:
    if not raw:
        return None
    return db.session.scalar(select(AuthToken).where(AuthToken.token_hash == sha256_text(raw)))


def _lock_token(raw: str) -> AuthToken | None:
    if not raw:
        return None
    return db.session.scalar(
        select(AuthToken).where(AuthToken.token_hash == sha256_text(raw)).with_for_update()
    )


def _token_usable(row: AuthToken | None, purpose: str) -> bool:
    return bool(
        row is not None
        and row.purpose == purpose
        and row.used_at is None
        and row.expires_at > utcnow()
    )
