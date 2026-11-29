import os
from pathlib import Path

from flask import Flask, g, make_response, render_template, request
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from app.auth.services import load_current_user
from app.config import apply_environment, validate_config
from app.errors import RateLimited, RateLimitUnavailable
from app.extensions import csrf, db, migrate
from app.operations.lockout import wait_label
from app.operations.logging import bind_request, configure_logging, log_response
from app.security import cookie_secure


def create_app(config_overrides: dict | None = None) -> Flask:
    app = Flask(__name__)
    apply_environment(app)
    if config_overrides:
        app.config.update(config_overrides)
        app.config["BASE_URL"] = str(app.config["BASE_URL"]).rstrip("/")
    validate_config(app)
    if app.config["APP_ENV"] == "production":
        app.debug = False
        app.config["DEBUG"] = False

    db.init_app(app)
    migrate.init_app(app, db, directory=str(Path(__file__).resolve().parent.parent / "migrations"))
    csrf.init_app(app)
    configure_logging(app)
    from app import database as _database  # noqa: F401

    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    from app.admin.routes import bp as admin_bp
    from app.analytics.routes import bp as analytics_bp
    from app.auth.routes import bp as auth_bp
    from app.cli import register_cli
    from app.operations.routes import bp as operations_bp
    from app.responses.routes import bp as responses_bp
    from app.site import bp as site_bp
    from app.surveys.routes import bp as surveys_bp

    app.register_blueprint(site_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(surveys_bp)
    app.register_blueprint(responses_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(operations_bp)
    register_cli(app)
    _register_hooks(app)
    _ensure_administrator(app)
    return app


def _ensure_administrator(app: Flask) -> None:
    email = app.config.get("ADMIN_EMAIL") or ""
    password = app.config.get("ADMIN_PASSWORD") or ""
    if app.config["APP_ENV"] == "test" or not email or not password:
        return
    with app.app_context():
        from app.admin.services import ensure_administrator

        try:
            ensure_administrator(email, password)
        except Exception as exc:
            app.logger.error(
                "admin_bootstrap_failed",
                extra={"event": "admin", "error_type": type(exc).__name__},
            )


def _register_hooks(app: Flask) -> None:
    @app.before_request
    def _before():
        bind_request()
        if request.endpoint not in {"operations.live", "operations.ready"}:
            load_current_user()

    @app.after_request
    def _after(response):
        response = log_response(response)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
        )
        response.headers["Cache-Control"] = "no-store"
        if cookie_secure(app.config["BASE_URL"], app.config["APP_ENV"]):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    @app.context_processor
    def _context():
        from app.responses.presentation import numeric_scale, question_layout

        return {
            "current_user": g.get("user"),
            "question_layout": question_layout,
            "numeric_scale": numeric_scale,
        }

    @app.errorhandler(CSRFError)
    def _csrf(_error):
        return render_template(
            "errors/400.html",
            message="Форма устарела или не прошла проверку CSRF. Обновите страницу и отправьте её снова.",
        ), 400

    @app.errorhandler(RateLimited)
    def _limited(error: RateLimited):
        response = make_response(render_template("errors/429.html", wait=wait_label(error.retry_after)), 429)
        response.headers["Retry-After"] = str(error.retry_after)
        return response

    @app.errorhandler(RateLimitUnavailable)
    def _rate_down(_error):
        return render_template("errors/503.html"), 503

    @app.errorhandler(404)
    def _not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(409)
    def _conflict(_error):
        return render_template("errors/409.html"), 409

    @app.errorhandler(413)
    def _large(_error):
        return render_template("errors/400.html", message="Слишком большой запрос."), 413

    @app.errorhandler(Exception)
    def _unexpected(error):
        if isinstance(error, HTTPException):
            return error
        app.logger.error(
            "unhandled",
            extra={"event": "error", "error_type": type(error).__name__, "request_id": getattr(g, "request_id", "")},
            exc_info=error,
        )
        db.session.rollback()
        return render_template("errors/500.html"), 500


def main() -> None:
    app = create_app()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
