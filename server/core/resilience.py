"""Fault-tolerance, global error handling, request telemetry, and safe DB helpers."""

import logging
import time
import uuid
from datetime import datetime, timezone
from flask import g, jsonify, request
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError
from werkzeug.exceptions import HTTPException

logger = logging.getLogger("emp.resilience")
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter("[%(asctime)s] %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

_START_TIME = time.time()
_ERROR_TELEMETRY = {
    "client_errors_4xx": 0,
    "server_errors_5xx": 0,
    "db_rollbacks": 0,
    "auth_rejections": 0,
    "last_error": None,
}


def get_uptime_seconds():
    return round(time.time() - _START_TIME, 2)


def get_error_telemetry():
    return dict(_ERROR_TELEMETRY)


def _record_error(bucket, message):
    if bucket in _ERROR_TELEMETRY and isinstance(_ERROR_TELEMETRY[bucket], int):
        _ERROR_TELEMETRY[bucket] += 1
    _ERROR_TELEMETRY["last_error"] = {
        "message": str(message),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def build_error_response(message, status_code=400, error_code="BAD_REQUEST", details=None):
    payload = {
        "error": message,
        "error_code": error_code,
        "status": status_code,
        "request_id": getattr(g, "request_id", None),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if details:
        payload["details"] = details
    return jsonify(payload), status_code


def safe_json_body():
    """Safely parse JSON request body without raising unhandled decoder errors."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def parse_positive_int(raw_value, field_name, default=None):
    if raw_value is None or raw_value == "":
        if default is not None:
            return default
        raise ValueError(f"{field_name} is required.")
    try:
        parsed = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid integer.") from exc
    if parsed < 1:
        raise ValueError(f"{field_name} must be a positive integer.")
    return parsed


def safe_db_commit(db_instance, context="database write"):
    """Commit active SQLAlchemy transaction with automatic rollback on failure."""
    try:
        db_instance.session.commit()
    except IntegrityError as exc:
        db_instance.session.rollback()
        _record_error("db_rollbacks", f"IntegrityError during {context}: {exc}")
        logger.warning("Integrity rollback during %s: %s", context, exc)
        raise
    except SQLAlchemyError as exc:
        db_instance.session.rollback()
        _record_error("db_rollbacks", f"SQLAlchemyError during {context}: {exc}")
        logger.error("Database rollback during %s: %s", context, exc)
        raise


def register_request_hooks(app):
    """Attach request IDs and response-time headers for observability."""

    @app.before_request
    def _attach_request_context():
        g.request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        g.request_started_at = time.perf_counter()

    @app.after_request
    def _attach_response_headers(response):
        req_id = getattr(g, "request_id", None)
        started = getattr(g, "request_started_at", None)
        if req_id:
            response.headers["X-Request-ID"] = req_id
        if started is not None:
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            response.headers["X-Response-Time-Ms"] = str(elapsed_ms)
        return response


def register_error_handlers(app, db_instance):
    """Register global exception handlers for clean, predictable API error responses."""

    @app.errorhandler(ValueError)
    def handle_value_error(exc):
        _record_error("client_errors_4xx", str(exc))
        return build_error_response(str(exc), 400, "VALIDATION_ERROR")

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(exc):
        db_instance.session.rollback()
        _record_error("db_rollbacks", str(exc))
        _record_error("client_errors_4xx", "Database constraint conflict.")
        return build_error_response(
            "A record conflict occurred. Please verify unique fields and try again.",
            409,
            "DATA_CONFLICT",
        )

    @app.errorhandler(OperationalError)
    def handle_operational_error(exc):
        db_instance.session.rollback()
        _record_error("db_rollbacks", str(exc))
        _record_error("server_errors_5xx", "Database temporarily unavailable.")
        logger.error("OperationalError: %s", exc)
        return build_error_response(
            "Database service is temporarily unavailable. Please retry shortly.",
            503,
            "DATABASE_UNAVAILABLE",
        )

    @app.errorhandler(SQLAlchemyError)
    def handle_sqlalchemy_error(exc):
        db_instance.session.rollback()
        _record_error("db_rollbacks", str(exc))
        _record_error("server_errors_5xx", "Database transaction error.")
        logger.error("SQLAlchemyError: %s", exc)
        return build_error_response(
            "An unexpected database error occurred. Transaction was safely rolled back.",
            500,
            "DATABASE_ERROR",
        )

    @app.errorhandler(HTTPException)
    def handle_http_exception(exc):
        code = exc.code or 500
        if 400 <= code < 500:
            _record_error("client_errors_4xx", exc.description)
        else:
            _record_error("server_errors_5xx", exc.description)
        return build_error_response(
            exc.description or "Request error.",
            code,
            (exc.name or "HTTP_ERROR").upper().replace(" ", "_"),
        )

    @app.errorhandler(Exception)
    def handle_unexpected_exception(exc):
        db_instance.session.rollback()
        _record_error("server_errors_5xx", str(exc))
        logger.exception("Unhandled server exception: %s", exc)
        return build_error_response(
            "An unexpected internal error occurred. Please try again later.",
            500,
            "INTERNAL_SERVER_ERROR",
        )


def register_jwt_handlers(jwt_manager):
    """Standardize all JWT authentication failure responses."""

    @jwt_manager.expired_token_loader
    def _expired_token(_jwt_header, _jwt_payload):
        _record_error("auth_rejections", "Expired JWT token")
        return build_error_response(
            "Your session has expired. Please sign in again.",
            401,
            "TOKEN_EXPIRED",
        )

    @jwt_manager.invalid_token_loader
    def _invalid_token(reason):
        _record_error("auth_rejections", f"Invalid JWT token: {reason}")
        return build_error_response(
            "Invalid authentication token. Please sign in again.",
            401,
            "TOKEN_INVALID",
        )

    @jwt_manager.unauthorized_loader
    def _missing_token(reason):
        _record_error("auth_rejections", f"Missing JWT token: {reason}")
        return build_error_response(
            "Authentication credentials are required to access this resource.",
            401,
            "AUTH_REQUIRED",
        )

    @jwt_manager.revoked_token_loader
    def _revoked_token(_jwt_header, _jwt_payload):
        _record_error("auth_rejections", "Revoked JWT token")
        return build_error_response(
            "Authentication token has been revoked.",
            401,
            "TOKEN_REVOKED",
        )
