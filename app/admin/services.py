from sqlalchemy import delete, func, select
from werkzeug.security import generate_password_hash

from app.auth.services import email_error, find_user_by_email, normalize_email, password_error
from app.database.models import Survey, User
from app.extensions import db
from app.security import utcnow


def managed_users() -> list[dict]:
    rows = db.session.execute(
        select(User, func.count(Survey.id))
        .outerjoin(Survey, Survey.owner_id == User.id)
        .group_by(User.id)
        .order_by(User.created_at, User.id)
    ).all()
    return [
        {
            "id": user.id,
            "email": user.email_normalized,
            "is_admin": user.is_admin,
            "created_label": user.created_at.strftime("%d.%m.%Y, %H:%M UTC"),
            "survey_count": int(count),
        }
        for user, count in rows
    ]


def create_managed_user(email: str, password: str, confirmation: str) -> str | None:
    normalized = normalize_email(email)
    message = email_error(email) or password_error(password, confirmation)
    if message:
        return message
    if find_user_by_email(normalized) is not None:
        return "Учётная запись с таким email уже есть."
    db.session.add(
        User(
            email_normalized=normalized,
            password_hash=generate_password_hash(password),
            email_verified_at=utcnow(),
            is_admin=False,
            created_at=utcnow(),
        )
    )
    db.session.commit()
    return None


def delete_managed_user(actor: User, user_id: int) -> str | None:
    target = db.session.get(User, user_id)
    if target is None:
        return "Пользователь не найден."
    if target.id == actor.id:
        return "Свой аккаунт здесь удалить нельзя."
    if target.is_admin:
        admins = int(db.session.scalar(select(func.count()).select_from(User).where(User.is_admin.is_(True))) or 0)
        if admins <= 1:
            return "Нельзя удалить единственного администратора."
    db.session.execute(delete(User).where(User.id == target.id))
    db.session.commit()
    return None


def ensure_administrator(email: str, password: str) -> str:
    message = email_error(email) or password_error(password)
    if message:
        raise ValueError(message)
    normalized = normalize_email(email)
    user = find_user_by_email(normalized)
    if user is None:
        db.session.add(
            User(
                email_normalized=normalized,
                password_hash=generate_password_hash(password),
                email_verified_at=utcnow(),
                is_admin=True,
                created_at=utcnow(),
            )
        )
        db.session.commit()
        return "created"
    changed = False
    if not user.is_admin:
        user.is_admin = True
        changed = True
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
        changed = True
    if changed:
        db.session.commit()
        return "promoted"
    return "exists"
