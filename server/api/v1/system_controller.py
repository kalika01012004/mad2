"""Health checks and fault-tolerance diagnostics endpoints."""

import os
from flask import Blueprint, jsonify
from sqlalchemy import text

from api.guards import require_roles
from caching.store import get_cache_metrics
from core.resilience import get_error_telemetry, get_uptime_seconds
from core.settings import ServerSettings
from database.entities import Booking, Course, Evaluation, Examination, User, db
from workers.jobs import probe_celery_broker

system_bp = Blueprint("system_health", __name__, url_prefix="/api/health")


def _probe_database():
    try:
        db.session.execute(text("SELECT 1"))
        return {"healthy": True, "engine": "sqlite"}
    except Exception as exc:
        db.session.rollback()
        return {"healthy": False, "error": str(exc)}


def _probe_storage_dirs():
    return {
        "csv_exports_writable": os.access(ServerSettings.EXPORTS_FOLDER, os.W_OK),
        "pdf_reports_writable": os.access(ServerSettings.REPORTS_FOLDER, os.W_OK),
    }


@system_bp.route("", methods=["GET"])
def health_overview():
    db_status = _probe_database()
    cache_status = get_cache_metrics()
    worker_status = probe_celery_broker()
    overall = "ok" if db_status["healthy"] else "degraded"

    return jsonify({
        "status": overall,
        "application": ServerSettings.APP_NAME,
        "version": ServerSettings.APP_VERSION,
        "uptime_seconds": get_uptime_seconds(),
        "database": db_status,
        "cache": cache_status,
        "workers": worker_status,
        "errors": get_error_telemetry(),
    }), (200 if db_status["healthy"] else 503)


@system_bp.route("/diagnostics", methods=["GET"])
@require_roles("admin")
def detailed_diagnostics():
    db_status = _probe_database()
    counts = {}
    if db_status["healthy"]:
        counts = {
            "users": User.query.count(),
            "courses": Course.query.count(),
            "examinations": Examination.query.count(),
            "bookings": Booking.query.count(),
            "evaluations": Evaluation.query.count(),
        }

    return jsonify({
        "status": "ok" if db_status["healthy"] else "degraded",
        "uptime_seconds": get_uptime_seconds(),
        "database": {**db_status, "counts": counts},
        "cache": get_cache_metrics(),
        "workers": probe_celery_broker(),
        "storage": _probe_storage_dirs(),
        "error_telemetry": get_error_telemetry(),
    }), 200
