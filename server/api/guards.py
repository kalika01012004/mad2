"""JWT verification and role-based access control decorators."""

from functools import wraps
from flask_jwt_extended import get_jwt, get_jwt_identity, verify_jwt_in_request
from core.resilience import build_error_response
from database.entities import User, db


def require_roles(*allowed_roles):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            verify_jwt_in_request()
            claims = get_jwt()
            if claims.get("role") not in allowed_roles:
                return build_error_response(
                    "Unauthorized for this role.", 403, "ROLE_FORBIDDEN"
                )
            try:
                uid = int(get_jwt_identity())
            except (TypeError, ValueError):
                return build_error_response(
                    "Malformed identity token.", 401, "TOKEN_INVALID"
                )
            usr = db.session.get(User, uid)
            if not usr or usr.status != "Active":
                return build_error_response(
                    "Account is inactive or missing.", 403, "ACCOUNT_INACTIVE"
                )
            return fn(*args, **kwargs)

        return wrapped

    return decorator


def resolve_authenticated_user():
    verify_jwt_in_request()
    try:
        uid = int(get_jwt_identity())
    except (TypeError, ValueError):
        return None
    return db.session.get(User, uid)
