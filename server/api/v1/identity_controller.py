"""Authentication, profile management, and user notification endpoints."""

import re
from flask import Blueprint, jsonify
from flask_jwt_extended import create_access_token, jwt_required

from api.guards import resolve_authenticated_user
from core.resilience import build_error_response, safe_db_commit, safe_json_body
from database.entities import Notification, User, db

identity_bp = Blueprint("identity", __name__, url_prefix="/api/auth")

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@identity_bp.route("/register", methods=["POST"])
def register_learner():
    body = safe_json_body()
    role = (body.get("role") or "student").strip().lower()
    if role != "student":
        return build_error_response(
            "Registration is only open to students. Admin and examiners cannot register here.",
            403,
            "ROLE_REGISTRATION_CLOSED",
        )

    name = (body.get("name") or "").strip()
    email = (body.get("email") or "").strip().lower()
    username = (body.get("username") or "").strip().lower()
    password = body.get("password") or ""
    contact = (body.get("contact_details") or "").strip()
    dept = (body.get("department") or "Computer Science").strip()
    roll_no = (body.get("roll_number") or "").strip().upper()

    if not name or len(name) < 2:
        return build_error_response("Name is required.", 400, "INVALID_NAME")
    if not email or not EMAIL_PATTERN.match(email):
        return build_error_response("Valid email is required.", 400, "INVALID_EMAIL")
    if not username:
        username = email.split("@")[0]
    if len(password) < 6:
        return build_error_response("Password must be at least 6 characters.", 400, "WEAK_PASSWORD")

    exists = User.query.filter((User.email == email) | (User.username == username)).first()
    if exists:
        return build_error_response("Email or username already exists.", 409, "DUPLICATE_ACCOUNT")

    student = User(
        name=name,
        email=email,
        username=username,
        role="student",
        contact_details=contact,
        department=dept,
        roll_number=roll_no,
        status="Active",
    )
    student.set_password(password)
    db.session.add(student)
    db.session.flush()

    if not student.roll_number:
        student.roll_number = f"26F{student.id:04d}"

    db.session.add(
        Notification(
            user_id=student.id,
            title="Welcome to EMP V2",
            message="Your student account is active. You can browse courses and book examination slots.",
            notif_type="system",
        )
    )
    safe_db_commit(db, "student registration")

    token = create_access_token(identity=str(student.id), additional_claims={"role": student.role})
    return jsonify({
        "message": "Student registered.",
        "access_token": token,
        "user": student.to_dict(),
    }), 201


@identity_bp.route("/login", methods=["POST"])
def authenticate():
    body = safe_json_body()
    raw_id = (body.get("identifier") or body.get("email") or body.get("username") or "").strip()
    if "(" in raw_id:
        raw_id = raw_id.split("(")[0].strip()
    ident = raw_id.lower()
    pwd = body.get("password") or ""

    if not ident or not pwd:
        return build_error_response("Username/email and password are required.", 400, "MISSING_CREDENTIALS")

    usr = User.query.filter(
        (db.func.lower(User.email) == ident)
        | (db.func.lower(User.username) == ident)
        | (db.func.lower(User.name) == ident)
        | (db.func.lower(User.roll_number) == ident)
    ).first()

    valid_pwd = bool(usr and (usr.check_password(pwd) or usr.check_password(pwd.strip())))
    if not usr or not valid_pwd:
        return build_error_response("Invalid username/email or password.", 401, "INVALID_CREDENTIALS")

    if usr.status != "Active":
        return build_error_response("Account is inactive.", 403, "ACCOUNT_INACTIVE")

    token = create_access_token(identity=str(usr.id), additional_claims={"role": usr.role})
    return jsonify({
        "message": f"Logged in as {usr.role}.",
        "access_token": token,
        "user": usr.to_dict(),
    }), 200


@identity_bp.route("/me", methods=["GET"])
@jwt_required()
def fetch_current_profile():
    usr = resolve_authenticated_user()
    if not usr:
        return build_error_response("User not found.", 404, "USER_NOT_FOUND")
    return jsonify({"user": usr.to_dict()}), 200


@identity_bp.route("/profile", methods=["PUT"])
@jwt_required()
def save_profile():
    usr = resolve_authenticated_user()
    if not usr:
        return build_error_response("User not found.", 404, "USER_NOT_FOUND")

    body = safe_json_body()
    if "name" in body and str(body["name"]).strip():
        usr.name = str(body["name"]).strip()
    if "contact_details" in body:
        usr.contact_details = str(body["contact_details"]).strip()
    if "department" in body and str(body["department"]).strip():
        usr.department = str(body["department"]).strip()
    if "roll_number" in body and usr.role == "student":
        usr.roll_number = str(body["roll_number"]).strip().upper()
    if "designation" in body and usr.role == "examiner":
        usr.designation = str(body["designation"]).strip()
    if "specialization" in body and usr.role == "examiner":
        usr.specialization = str(body["specialization"]).strip()
    if "bio" in body:
        usr.bio = str(body["bio"]).strip()
    if "gchat_webhook" in body:
        usr.gchat_webhook = str(body["gchat_webhook"]).strip()

    new_pwd = body.get("new_password")
    if new_pwd:
        if len(str(new_pwd)) < 6:
            return build_error_response("New password must be at least 6 characters.", 400, "WEAK_PASSWORD")
        usr.set_password(str(new_pwd))

    safe_db_commit(db, "profile update")
    return jsonify({"message": "Profile saved.", "user": usr.to_dict()}), 200


@identity_bp.route("/notifications", methods=["GET"])
@jwt_required()
def fetch_notifications():
    usr = resolve_authenticated_user()
    if not usr:
        return build_error_response("User not found.", 404, "USER_NOT_FOUND")
    rows = (
        Notification.query.filter_by(user_id=usr.id)
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    unread = Notification.query.filter_by(user_id=usr.id, is_read=False).count()
    return jsonify({
        "notifications": [n.to_dict() for n in rows],
        "unread_count": unread,
    }), 200


@identity_bp.route("/notifications/<int:notif_id>/read", methods=["PUT"])
@jwt_required()
def read_single_notification(notif_id):
    usr = resolve_authenticated_user()
    if not usr:
        return build_error_response("User not found.", 404, "USER_NOT_FOUND")
    row = Notification.query.filter_by(id=notif_id, user_id=usr.id).first()
    if not row:
        return build_error_response("Notification not found.", 404, "NOTIFICATION_NOT_FOUND")
    row.is_read = True
    safe_db_commit(db, "mark notification read")
    return jsonify({"message": "Marked read."}), 200


@identity_bp.route("/notifications/read-all", methods=["PUT"])
@jwt_required()
def read_all_notifications():
    usr = resolve_authenticated_user()
    if not usr:
        return build_error_response("User not found.", 404, "USER_NOT_FOUND")
    Notification.query.filter_by(user_id=usr.id, is_read=False).update({"is_read": True})
    safe_db_commit(db, "mark all notifications read")
    return jsonify({"message": "All marked read."}), 200
