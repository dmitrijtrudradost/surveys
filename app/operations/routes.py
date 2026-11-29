from flask import Blueprint, jsonify

from app.operations.status import readiness

bp = Blueprint("operations", __name__)


@bp.get("/health/live")
def live():
    return jsonify(status="live")


@bp.get("/health/ready")
def ready():
    if readiness():
        return jsonify(status="ready")
    return jsonify(status="unavailable"), 503
