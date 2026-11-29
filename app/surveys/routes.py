from copy import deepcopy

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from app.auth.routes import login_required
from app.errors import ConflictError, FormInvalid
from app.surveys import services
from app.surveys.templates_data import SURVEY_TEMPLATES
from app.surveys.validation import blank_survey_form, parse_survey_form

bp = Blueprint("surveys", __name__)


def _values_from_survey(survey) -> dict:
    return {
        "title": survey.title,
        "description": survey.description,
        "questions": [
            {
                "text": question.text,
                "options": [option.text for option in question.options],
                "allow_custom": question.allow_custom,
            }
            for question in survey.questions
        ],
    }


@bp.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", surveys=services.list_owned(g.user.id))


@bp.route("/surveys/new", methods=["GET", "POST"])
@login_required
def new():
    errors = []
    template = SURVEY_TEMPLATES.get(request.args.get("template", "")) if request.method == "GET" else None
    values = deepcopy(template) if template else blank_survey_form()
    if request.method == "POST":
        try:
            data = parse_survey_form(request.form)
        except FormInvalid as exc:
            return render_template("surveys/form.html", errors=exc.errors, values=exc.values, mode="new"), 400
        survey = services.create_survey(g.user.id, data)
        flash("Черновик опроса сохранён.", "success")
        return redirect(url_for("surveys.detail", survey_id=survey.id))
    return render_template("surveys/form.html", errors=errors, values=values, mode="new")


@bp.get("/surveys/<int:survey_id>")
@login_required
def detail(survey_id: int):
    survey = services.load_owned(survey_id, g.user.id)
    if survey is None:
        abort(404)
    return render_template("surveys/detail.html", survey=survey, public_url=services.public_url(survey))


@bp.route("/surveys/<int:survey_id>/edit", methods=["GET", "POST"])
@login_required
def edit(survey_id: int):
    survey = services.load_owned(survey_id, g.user.id)
    if survey is None:
        abort(404)
    if survey.status != "draft":
        flash("Редактировать можно только черновик.", "error")
        return redirect(url_for("surveys.detail", survey_id=survey.id))
    values = _values_from_survey(survey)
    if request.method == "POST":
        try:
            data = parse_survey_form(request.form)
        except FormInvalid as exc:
            return render_template("surveys/form.html", errors=exc.errors, values=exc.values, mode="edit", survey=survey), 400
        try:
            services.update_survey(survey.id, g.user.id, data)
        except ConflictError as exc:
            flash(exc.message, "error")
            return redirect(url_for("surveys.detail", survey_id=survey.id))
        flash("Черновик обновлён.", "success")
        return redirect(url_for("surveys.detail", survey_id=survey.id))
    return render_template("surveys/form.html", errors=[], values=values, mode="edit", survey=survey)


def _act(survey_id: int, action):
    survey = services.load_owned(survey_id, g.user.id)
    if survey is None:
        abort(404)
    try:
        return action(survey.id, g.user.id)
    except ConflictError as exc:
        if exc.message == "Опрос не найден":
            abort(404)
        flash(exc.message, "error")
        return None


@bp.post("/surveys/<int:survey_id>/publish")
@login_required
def publish(survey_id: int):
    result = _act(survey_id, services.publish_survey)
    if result is not None:
        flash("Опрос опубликован. Ссылка ниже доступна респондентам.", "success")
    return redirect(url_for("surveys.detail", survey_id=survey_id))


@bp.post("/surveys/<int:survey_id>/close")
@login_required
def close(survey_id: int):
    result = _act(survey_id, services.close_survey)
    if result is not None:
        flash("Сбор ответов закрыт. Это действие необратимо.", "success")
    return redirect(url_for("surveys.detail", survey_id=survey_id))


@bp.post("/surveys/<int:survey_id>/copy")
@login_required
def copy(survey_id: int):
    survey = services.load_owned(survey_id, g.user.id)
    if survey is None:
        abort(404)
    created = services.copy_survey(survey.id, g.user.id)
    flash("Создан новый черновик без прежних ответов.", "success")
    return redirect(url_for("surveys.detail", survey_id=created.id))


@bp.post("/surveys/<int:survey_id>/delete")
@login_required
def delete(survey_id: int):
    survey = services.load_owned(survey_id, g.user.id)
    if survey is None:
        abort(404)
    if request.form.get("confirm") != "yes":
        flash("Чтобы удалить опрос, отметьте подтверждение.", "error")
        return redirect(url_for("surveys.detail", survey_id=survey.id))
    services.delete_survey(survey.id, g.user.id)
    flash("Опрос и ответы удалены без возможности восстановления в сервисе.", "success")
    return redirect(url_for("surveys.dashboard"))
