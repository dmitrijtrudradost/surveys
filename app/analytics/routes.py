import json

from flask import Blueprint, Response, abort, g, render_template, request

from app.analytics.services import survey_report, survey_results_document
from app.auth.routes import login_required
from app.surveys.services import load_owned

bp = Blueprint("analytics", __name__)


@bp.get("/surveys/<int:survey_id>/stats")
@login_required
def stats(survey_id: int):
    survey = load_owned(survey_id, g.user.id)
    if survey is None:
        abort(404)
    try:
        page = int(request.args.get("page", "1"))
    except ValueError:
        page = 1
    report = survey_report(survey.id, page)
    return render_template("surveys/stats.html", survey=survey, stats=report)


@bp.get("/surveys/<int:survey_id>/results.json")
@login_required
def export_results(survey_id: int):
    survey = load_owned(survey_id, g.user.id)
    if survey is None:
        abort(404)
    payload = json.dumps(survey_results_document(survey), ensure_ascii=False, indent=2)
    response = Response(payload, mimetype="application/json; charset=utf-8")
    response.headers["Content-Disposition"] = f'attachment; filename="survey-{survey.id}-results.json"'
    return response
