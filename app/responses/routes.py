from flask import Blueprint, abort, make_response, redirect, render_template, request, url_for

from app.operations.ratelimit import client_ip, enforce
from app.responses.services import issue_nonce, issue_submission_key, submit_response
from app.security import cookie_secure
from app.surveys.services import find_public

bp = Blueprint("responses", __name__)


def _set_nonce(response, raw: str | None):
    from flask import current_app

    if not raw:
        return response
    response.set_cookie(
        current_app.config["RESPONDENT_COOKIE_NAME"],
        raw,
        max_age=current_app.config["FORM_MAX_AGE_SECONDS"],
        httponly=True,
        secure=cookie_secure(current_app.config["BASE_URL"], current_app.config["APP_ENV"]),
        samesite="Lax",
        path="/",
    )
    return response


def _visible_survey(token: str):
    survey = find_public(token)
    if survey is None or survey.status == "draft":
        abort(404)
    return survey


@bp.route("/survey/<token>", methods=["GET", "POST"])
def fill(token: str):
    survey = _visible_survey(token)
    if request.method == "GET":
        if survey.status == "closed":
            return render_template("responses/closed.html", survey=survey)
        nonce, new_cookie = issue_nonce(request.cookies.get(_cookie_name()))
        submission_key = issue_submission_key(survey, nonce)
        response = make_response(
            render_template(
                "responses/fill.html",
                survey=survey,
                submission_key=submission_key,
                errors=[],
                selections={},
                custom_texts={},
            )
        )
        return _set_nonce(response, new_cookie)
    enforce([("submit_ip_survey", f"{client_ip()}|{survey.id}")])
    if survey.status == "closed":
        nonce, _new_cookie = issue_nonce(request.cookies.get(_cookie_name()))
        outcome = submit_response(survey, request.form, nonce)
        if outcome.code == "replay":
            return redirect(url_for("responses.thanks", token=token), code=303)
        abort(409)
    nonce, _new_cookie = issue_nonce(request.cookies.get(_cookie_name()))
    outcome = submit_response(survey, request.form, nonce)
    if outcome.code in {"created", "replay"}:
        return redirect(url_for("responses.thanks", token=token), code=303)
    if outcome.code == "closed":
        abort(409)
    if outcome.code == "not_found":
        abort(404)
    fresh_nonce, new_cookie = issue_nonce(request.cookies.get(_cookie_name()))
    response = make_response(
        render_template(
            "responses/fill.html",
            survey=survey,
            submission_key=request.form.get("submission_key", ""),
            errors=outcome.errors,
            selections=outcome.selections,
            custom_texts=outcome.custom_texts,
        ),
        400,
    )
    return _set_nonce(response, new_cookie if fresh_nonce else None)


@bp.get("/survey/<token>/thanks")
def thanks(token: str):
    survey = _visible_survey(token)
    return render_template("responses/thanks.html", survey=survey)


def _cookie_name() -> str:
    from flask import current_app

    return current_app.config["RESPONDENT_COOKIE_NAME"]
