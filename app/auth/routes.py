from functools import wraps

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.auth import services
from app.errors import RateLimited
from app.operations.ratelimit import client_ip, enforce
from app.security import cookie_secure, safe_next

bp = Blueprint("auth", __name__, url_prefix="/auth")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get("user") is None:
            query = request.query_string.decode()
            target = request.path if not query else f"{request.path}?{query}"
            return redirect(url_for("auth.login", next=target))
        return view(*args, **kwargs)

    return wrapped


def set_author_cookie(response, raw: str):
    from flask import current_app

    response.set_cookie(
        current_app.config["AUTHOR_COOKIE_NAME"],
        raw,
        max_age=current_app.config["SESSION_DAYS"] * 86400,
        httponly=True,
        secure=cookie_secure(current_app.config["BASE_URL"], current_app.config["APP_ENV"]),
        samesite="Lax",
        path="/",
    )
    return response


def clear_author_cookie(response):
    from flask import current_app

    response.delete_cookie(current_app.config["AUTHOR_COOKIE_NAME"], path="/")
    return response


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.get("user") is not None:
        return redirect(url_for("surveys.dashboard"))
    errors = []
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "")
        enforce(
            [
                ("register_ip", client_ip()),
                ("register_email", services.normalize_email(email)[:254]),
            ]
        )
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirm", "")
        message = services.email_error(email) or services.password_error(password, confirmation)
        if message:
            errors.append(message)
        else:
            user, extra = services.register_user(email, password)
            if user is None:
                errors.append(extra)
            else:
                flash("Аккаунт создан. Подтвердите email по ссылке из письма, чтобы публиковать опросы.", "success")
                response = redirect(url_for("surveys.dashboard"))
                return set_author_cookie(response, extra)
    return render_template("auth/register.html", errors=errors, email=email)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("user") is not None and request.method == "GET":
        return redirect(url_for("surveys.dashboard"))
    errors = []
    email = ""
    next_url = safe_next(request.args.get("next")) or safe_next(request.form.get("next"))
    if request.method == "POST":
        email = request.form.get("email", "")
        normalized = services.normalize_email(email)[:254]
        from app.operations.lockout import (
            clear_login_lock,
            login_lock_remaining,
            note_login_failure,
        )

        remaining = login_lock_remaining(normalized, client_ip())
        if remaining:
            raise RateLimited(remaining)
        user, extra = services.authenticate(email, request.form.get("password", ""))
        if user is None:
            note_login_failure(normalized, client_ip())
            errors.append(extra)
        else:
            clear_login_lock(normalized)
            response = redirect(next_url or url_for("surveys.dashboard"))
            return set_author_cookie(response, extra)
    return render_template("auth/login.html", errors=errors, email=email, next_url=next_url or "")


@bp.post("/logout")
def logout():
    services.logout_current()
    response = redirect(url_for("site.home"))
    return clear_author_cookie(response)


@bp.route("/verify/<token>", methods=["GET", "POST"])
def verify(token: str):
    if request.method == "GET":
        return render_template("auth/verify.html", token_ok=services.peek_token(token, "verify_email"))
    if not services.consume_verification(token):
        flash("Ссылка недействительна или устарела.", "error")
        return redirect(url_for("auth.login"))
    flash("Email подтверждён.", "success")
    return redirect(url_for("surveys.dashboard" if g.get("user") else "auth.login"))


@bp.post("/verify/resend")
@login_required
def resend():
    enforce([("resend_ip", client_ip()), ("resend_email", g.user.email_normalized)])
    if g.user.email_verified_at is not None:
        flash("Email уже подтверждён.", "success")
    else:
        services.resend_verification(g.user)
        flash("Письмо с подтверждением поставлено в очередь.", "success")
    return redirect(url_for("surveys.dashboard"))


@bp.route("/reset", methods=["GET", "POST"])
def reset_request():
    if request.method == "POST":
        email = request.form.get("email", "")
        enforce([("reset_ip", client_ip()), ("reset_email", services.normalize_email(email)[:254])])
        services.request_password_reset(email)
        return render_template("auth/reset_sent.html")
    return render_template("auth/reset_request.html")


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset_password(token: str):
    token_ok = services.peek_token(token, "reset_password")
    errors = []
    if request.method == "POST":
        if not token_ok:
            return render_template("auth/reset_form.html", token_ok=False, errors=[])
        message = services.consume_password_reset(
            token,
            request.form.get("password", ""),
            request.form.get("password_confirm") if "password_confirm" in request.form else None,
        )
        if message:
            errors.append(message)
            token_ok = services.peek_token(token, "reset_password")
        else:
            flash("Пароль обновлён. Войдите с новым паролем. Прежние сессии отозваны.", "success")
            response = redirect(url_for("auth.login"))
            return clear_author_cookie(response)
    return render_template("auth/reset_form.html", token_ok=token_ok, errors=errors)


@bp.route("/account", methods=["GET"])
@login_required
def account():
    return render_template("auth/account.html", errors=[], password_errors=[])


@bp.post("/account/password")
@login_required
def change_password():
    enforce([("password_ip", client_ip()), ("password_user", str(g.user.id))])
    session = g.get("auth_session")
    message = services.change_password(
        g.user,
        request.form.get("current_password", ""),
        request.form.get("password", ""),
        request.form.get("password_confirm", ""),
        session.id if session is not None else None,
    )
    if message:
        return render_template("auth/account.html", errors=[], password_errors=[message]), 400
    flash("Пароль обновлён. Другие сессии этого аккаунта завершены.", "success")
    return redirect(url_for("auth.account"))


@bp.post("/account/delete")
@login_required
def delete_account():
    if request.form.get("confirm") != "yes":
        return render_template("auth/account.html", errors=["Подтвердите удаление аккаунта."], password_errors=[]), 400
    message = services.delete_account(g.user, request.form.get("password", ""))
    if message:
        return render_template("auth/account.html", errors=[message], password_errors=[]), 400
    flash("Аккаунт и связанные опросы удалены. Копии в резервных копиях хранятся до истечения их срока.", "success")
    response = redirect(url_for("site.home"))
    return clear_author_cookie(response)
