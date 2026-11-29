from functools import wraps

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.admin import services

bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            return redirect(url_for("auth.login", next=request.path))
        if not g.user.is_admin:
            abort(404)
        return view(*args, **kwargs)

    return wrapped


@bp.get("/users")
@admin_required
def users():
    return render_template("admin/users.html", users=services.managed_users(), errors=[], email="")


@bp.post("/users")
@admin_required
def create_user():
    email = request.form.get("email", "")
    message = services.create_managed_user(
        email,
        request.form.get("password", ""),
        request.form.get("password_confirm", ""),
    )
    if message:
        return render_template("admin/users.html", users=services.managed_users(), errors=[message], email=email), 400
    flash("Пользователь добавлен. Адрес сразу подтверждён.", "success")
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:user_id>/delete")
@admin_required
def delete_user(user_id: int):
    if request.form.get("confirm") != "yes":
        return render_template(
            "admin/users.html",
            users=services.managed_users(),
            errors=["Подтвердите удаление пользователя."],
            email="",
        ), 400
    message = services.delete_managed_user(g.user, user_id)
    if message:
        return render_template("admin/users.html", users=services.managed_users(), errors=[message], email=""), 400
    flash("Пользователь удалён вместе с его опросами.", "success")
    return redirect(url_for("admin.users"))
