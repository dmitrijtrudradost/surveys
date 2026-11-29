from flask import Blueprint, current_app, g, render_template, send_from_directory

bp = Blueprint("site", __name__)


@bp.get("/")
def home():
    return render_template("home.html")


@bp.get("/favicon.ico")
def favicon():
    return send_from_directory(current_app.static_folder, "favicon.ico", mimetype="image/x-icon")


@bp.get("/legal/terms")
def terms():
    return render_template("legal/terms.html")


@bp.get("/legal/privacy")
def privacy():
    return render_template("legal/privacy.html")


def current_user():
    return g.get("user")
