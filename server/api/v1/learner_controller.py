"""Student dashboard, exam search, slot booking, scorecards, and CSV export endpoints."""

import os
from datetime import date
from flask import Blueprint, jsonify, request, send_file, send_from_directory

from api.guards import require_roles, resolve_authenticated_user
from caching.store import fetch_cached, purge_cache_prefixes, store_cached
from core.resilience import build_error_response, parse_positive_int, safe_db_commit, safe_json_body
from core.settings import ServerSettings
from database.entities import (
    Booking,
    Course,
    Examination,
    ExaminationSlot,
    Notification,
    db,
)
from workers.jobs import (
    dispatch_background_job,
    export_learner_history_csv,
    render_scorecard_pdf,
)

learner_bp = Blueprint("learner", __name__, url_prefix="/api/student")


@learner_bp.route("/dashboard", methods=["GET"])
@require_roles("student")
def learner_dashboard():
    usr = resolve_authenticated_user()

    exams_list = fetch_cached("exams:student_available")
    if exams_list is None:
        rows = (
            Examination.query.filter(Examination.status != "Draft")
            .order_by(Examination.created_at.desc())
            .all()
        )
        exams_list = [e.to_dict(include_details=True) for e in rows]
        store_cached("exams:student_available", exams_list, timeout=90)

    slots_list = fetch_cached("slots:student_available")
    if slots_list is None:
        open_rows = (
            ExaminationSlot.query.filter(
                ExaminationSlot.status == "Available",
                ExaminationSlot.available_seats > 0,
            )
            .order_by(ExaminationSlot.date.asc(), ExaminationSlot.start_time.asc())
            .all()
        )
        slots_list = [s.to_dict() for s in open_rows if s.examination and s.examination.status != "Draft"]
        store_cached("slots:student_available", slots_list, timeout=60)

    my_bk = (
        Booking.query.filter_by(student_id=usr.id)
        .order_by(Booking.booking_date.desc())
        .all()
    )
    bk_dicts = [b.to_dict() for b in my_bk]

    today_str = date.today().isoformat()
    upcoming = [b for b in bk_dicts if b["status"] == "Booked" and b["slot_date"] >= today_str]
    booked_exam_ids = [b["examination_id"] for b in bk_dicts if b["status"] in ("Booked", "Completed")]
    published = [b for b in bk_dicts if b["evaluation"] and b["results_published"]]
    courses = Course.query.filter_by(status="Active").order_by(Course.code.asc()).all()

    return jsonify({
        "summary": {
            "available_examinations_count": len(exams_list),
            "available_slots_count": len(slots_list),
            "upcoming_examinations_count": len(upcoming),
            "total_bookings_count": len(bk_dicts),
            "published_results_count": len(published),
        },
        "courses": [c.to_dict() for c in courses],
        "available_examinations": exams_list,
        "available_slots": slots_list,
        "upcoming_examinations": upcoming,
        "bookings": bk_dicts,
        "active_booked_exam_ids": booked_exam_ids,
        "published_results": published,
    }), 200


@learner_bp.route("/examinations", methods=["GET"])
@require_roles("student")
def filter_examinations():
    q = (request.args.get("q") or "").strip().lower()
    cid = request.args.get("course_id", type=int)
    etype = (request.args.get("exam_type") or "").strip()
    st = (request.args.get("status") or "").strip()

    key = f"exams:search:{q}:{cid}:{etype}:{st}"
    cached = fetch_cached(key)
    if cached is not None:
        return jsonify({"examinations": cached, "cached": True}), 200

    qry = Examination.query.filter(Examination.status != "Draft")
    if cid:
        qry = qry.filter_by(course_id=cid)
    if etype:
        qry = qry.filter_by(exam_type=etype)
    if st:
        qry = qry.filter_by(status=st)

    rows = qry.order_by(Examination.created_at.desc()).all()
    out = []
    for ex in rows:
        if q:
            cmatch = ex.course and (q in ex.course.code.lower() or q in ex.course.name.lower())
            if not (q in ex.name.lower() or q in ex.exam_type.lower() or cmatch):
                continue
        out.append(ex.to_dict(include_details=True))

    store_cached(key, out, timeout=90)
    return jsonify({"examinations": out, "cached": False}), 200


@learner_bp.route("/examinations/<int:exam_id>/slots", methods=["GET"])
@require_roles("student")
def fetch_exam_slots(exam_id):
    key = f"slots:exam:{exam_id}"
    cached = fetch_cached(key)
    if cached is not None:
        return jsonify({"slots": cached, "cached": True}), 200

    exam = db.session.get(Examination, exam_id)
    if not exam or exam.status == "Draft":
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    rows = (
        ExaminationSlot.query.filter_by(examination_id=exam.id)
        .filter(ExaminationSlot.status != "Cancelled")
        .order_by(ExaminationSlot.date.asc(), ExaminationSlot.start_time.asc())
        .all()
    )
    out = [s.to_dict(include_bookings=False) for s in rows]
    store_cached(key, out, timeout=60)
    return jsonify({"slots": out, "cached": False}), 200


@learner_bp.route("/bookings", methods=["GET"])
@require_roles("student")
def fetch_learner_bookings():
    usr = resolve_authenticated_user()
    rows = Booking.query.filter_by(student_id=usr.id).order_by(Booking.booking_date.desc()).all()
    return jsonify({"bookings": [b.to_dict() for b in rows]}), 200


@learner_bp.route("/bookings", methods=["POST"])
@require_roles("student")
def reserve_slot():
    usr = resolve_authenticated_user()
    body = safe_json_body()
    sid = body.get("slot_id")
    if not sid:
        return build_error_response("slot_id is required.", 400)

    slot = db.session.get(ExaminationSlot, parse_positive_int(sid, "slot_id"))
    if not slot:
        return build_error_response("Slot not found.", 404, "SLOT_NOT_FOUND")

    exam = slot.examination
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    if not exam.is_slot_booking_allowed():
        return build_error_response(
            f"Booking is closed for '{exam.name}' ({exam.slot_booking_start} to {exam.slot_booking_end}).",
            400,
            "BOOKING_WINDOW_CLOSED",
        )

    existing = Booking.query.filter(
        Booking.student_id == usr.id,
        Booking.examination_id == exam.id,
        Booking.status.in_(["Booked", "Completed"]),
    ).first()
    if existing:
        return build_error_response(
            f"You already have a booking for '{exam.name}'. Only one slot is allowed per examination.",
            409,
            "DUPLICATE_BOOKING",
        )

    slot.recalculate_seats()
    if slot.status != "Available" or slot.available_seats <= 0:
        return build_error_response("This slot is full or unavailable.", 400, "SLOT_FULL")

    bk = Booking(
        student_id=usr.id,
        slot_id=slot.id,
        examination_id=exam.id,
        status="Booked",
    )
    db.session.add(bk)
    db.session.flush()

    slot.recalculate_seats()

    db.session.add(
        Notification(
            user_id=usr.id,
            title=f"Slot Booked: {exam.name}",
            message=(
                f"Booked slot on {slot.date} ({slot.start_time}-{slot.end_time}) "
                f"with {slot.examiner.name if slot.examiner else ''}."
            ),
            notif_type="booking",
        )
    )
    safe_db_commit(db, "book slot")

    purge_cache_prefixes("admin:", "exams:", "slots:")
    return jsonify({
        "message": "Slot booked.",
        "booking": bk.to_dict(),
        "slot": slot.to_dict(),
    }), 201


@learner_bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
@require_roles("student")
def revoke_booking(booking_id):
    usr = resolve_authenticated_user()
    bk = Booking.query.filter_by(id=booking_id, student_id=usr.id).first()
    if not bk:
        return build_error_response("Booking not found.", 404, "BOOKING_NOT_FOUND")

    if bk.status != "Booked":
        return build_error_response(f"Cannot cancel booking with status '{bk.status}'.", 400)

    if bk.evaluation:
        return build_error_response("Cannot cancel an evaluated booking.", 400)

    exam = bk.examination
    today_str = date.today().isoformat()

    if exam and exam.slot_booking_end and today_str > exam.slot_booking_end and not exam.slot_booking_open:
        return build_error_response(f"Cancellation deadline ({exam.slot_booking_end}) has passed.", 400)

    bk.status = "Cancelled"
    slot = bk.slot
    db.session.flush()
    if slot:
        slot.recalculate_seats()

    db.session.add(
        Notification(
            user_id=usr.id,
            title=f"Booking Cancelled: {exam.name if exam else 'Examination'}",
            message=f"Cancelled booking for '{exam.name if exam else ''}' on {slot.date if slot else ''}.",
            notif_type="cancellation",
        )
    )
    safe_db_commit(db, "cancel booking")

    purge_cache_prefixes("admin:", "exams:", "slots:")
    return jsonify({"message": "Booking cancelled.", "booking": bk.to_dict()}), 200


@learner_bp.route("/results", methods=["GET"])
@require_roles("student")
def fetch_published_results():
    usr = resolve_authenticated_user()
    rows = Booking.query.filter_by(student_id=usr.id).order_by(Booking.booking_date.desc()).all()
    out = [b.to_dict() for b in rows if b.evaluation and b.examination and b.examination.results_published]
    return jsonify({"results": out}), 200


@learner_bp.route("/bookings/<int:booking_id>/scorecard", methods=["GET"])
@require_roles("student", "admin")
def fetch_scorecard_pdf(booking_id):
    usr = resolve_authenticated_user()
    bk = db.session.get(Booking, booking_id)
    if not bk:
        return build_error_response("Booking not found.", 404, "BOOKING_NOT_FOUND")
    if usr.role == "student" and bk.student_id != usr.id:
        return build_error_response("Access denied.", 403)
    if not bk.evaluation or (usr.role == "student" and not bk.examination.results_published):
        return build_error_response("Scorecard not available yet.", 400)

    pdf = render_scorecard_pdf(bk.id)
    if not pdf or not os.path.exists(pdf):
        return build_error_response("Could not generate scorecard PDF.", 500, "PDF_GENERATION_FAILED")

    return send_file(pdf, as_attachment=True, download_name=os.path.basename(pdf))


@learner_bp.route("/exports/csv", methods=["POST"])
@require_roles("student")
def request_csv_export():
    usr = resolve_authenticated_user()
    info = dispatch_background_job(export_learner_history_csv, usr.id)
    res = info.get("result") or {}
    return jsonify({
        "message": "Examination history CSV exported.",
        "dispatch": info,
        "download_url": res.get("download_url"),
        "filename": res.get("filename"),
    }), 200


@learner_bp.route("/exports/download/<path:filename>", methods=["GET"])
def serve_csv_export(filename):
    return send_from_directory(ServerSettings.EXPORTS_FOLDER, filename, as_attachment=True)
