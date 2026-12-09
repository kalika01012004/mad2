"""Administrator governance endpoints: analytics, courses, exams, rubrics, examiners, slots, bookings, search, and jobs."""

from flask import Blueprint, jsonify, request, send_from_directory

from api.guards import require_roles
from caching.store import fetch_cached, get_cache_metrics, purge_cache_prefixes, store_cached
from core.resilience import build_error_response, parse_positive_int, safe_db_commit, safe_json_body
from core.settings import ServerSettings
from database.entities import (
    Booking,
    Course,
    Evaluation,
    Examination,
    ExaminationRubric,
    ExaminationSlot,
    ExaminerAssignment,
    JobExecutionLog,
    Notification,
    User,
    db,
)
from workers.jobs import (
    compile_monthly_report,
    deliver_email_safe,
    dispatch_background_job,
    dispatch_daily_reminders,
)

governance_bp = Blueprint("governance", __name__, url_prefix="/api/admin")


@governance_bp.route("/dashboard", methods=["GET"])
@require_roles("admin")
def governance_dashboard():
    cached = fetch_cached("admin:dashboard")
    if cached:
        cached["cache_info"] = get_cache_metrics()
        return jsonify(cached), 200

    courses_cnt = Course.query.count()
    exams_cnt = Examination.query.count()
    students_cnt = User.query.filter_by(role="student").count()
    examiners_cnt = User.query.filter_by(role="examiner").count()
    slots_cnt = ExaminationSlot.query.count()
    bookings_cnt = Booking.query.count()
    booked_cnt = Booking.query.filter_by(status="Booked").count()
    completed_cnt = Booking.query.filter_by(status="Completed").count()
    cancelled_cnt = Booking.query.filter_by(status="Cancelled").count()
    evals_cnt = Evaluation.query.count()

    exams = Examination.query.all()
    exam_labels = []
    exam_bookings = []
    exam_evals = []
    for ex in exams:
        exam_labels.append(ex.name)
        b_total = Booking.query.filter(Booking.examination_id == ex.id, Booking.status != "Cancelled").count()
        e_total = Evaluation.query.filter_by(examination_id=ex.id).count()
        exam_bookings.append(b_total)
        exam_evals.append(e_total)

    examiners = User.query.filter_by(role="examiner").all()
    exm_labels = []
    exm_slots = []
    exm_evals = []
    for exm in examiners:
        exm_labels.append(exm.name)
        exm_slots.append(ExaminationSlot.query.filter_by(examiner_id=exm.id).count())
        exm_evals.append(Evaluation.query.filter_by(examiner_id=exm.id).count())

    status_map = {}
    for st in ["Draft", "Slot Creation", "Booking Open", "Closed", "Completed"]:
        status_map[st] = Examination.query.filter_by(status=st).count()

    data = {
        "summary": {
            "total_courses": courses_cnt,
            "total_examinations": exams_cnt,
            "total_students": students_cnt,
            "total_examiners": examiners_cnt,
            "total_slots": slots_cnt,
            "total_bookings": bookings_cnt,
            "active_bookings": booked_cnt,
            "completed_bookings": completed_cnt,
            "cancelled_bookings": cancelled_cnt,
            "total_evaluations": evals_cnt,
        },
        "charts": {
            "popular_examinations": {
                "labels": exam_labels,
                "bookings": exam_bookings,
                "evaluations": exam_evals,
            },
            "examiner_workload": {
                "labels": exm_labels,
                "slots_created": exm_slots,
                "evaluations_completed": exm_evals,
            },
            "booking_trends": {
                "labels": ["Booked", "Completed", "Cancelled"],
                "data": [booked_cnt, completed_cnt, cancelled_cnt],
            },
            "exam_status_distribution": {
                "labels": list(status_map.keys()),
                "data": list(status_map.values()),
            },
        },
        "cache_info": get_cache_metrics(),
    }
    store_cached("admin:dashboard", data, timeout=60)
    return jsonify(data), 200


@governance_bp.route("/courses", methods=["GET"])
@require_roles("admin")
def list_courses():
    rows = Course.query.order_by(Course.code.asc()).all()
    return jsonify({"courses": [c.to_dict() for c in rows]}), 200


@governance_bp.route("/courses", methods=["POST"])
@require_roles("admin")
def create_course():
    body = safe_json_body()
    code = (body.get("code") or "").strip().upper()
    name = (body.get("name") or "").strip()
    desc = (body.get("description") or "").strip()
    dept = (body.get("department") or "Computer Science").strip()
    credits = parse_positive_int(body.get("credits"), "credits", default=4)
    sem = (body.get("semester") or "Term 1 - 2026").strip()
    status = (body.get("status") or "Active").strip()

    if not code or not name:
        return build_error_response("Course code and name are required.", 400)

    if Course.query.filter_by(code=code).first():
        return build_error_response(f"Course code '{code}' already exists.", 409, "DUPLICATE_COURSE")

    course = Course(
        code=code,
        name=name,
        description=desc,
        department=dept,
        credits=credits,
        semester=sem,
        status=status,
    )
    db.session.add(course)
    safe_db_commit(db, "create course")
    purge_cache_prefixes("admin:", "exams:", "courses:")
    return jsonify({"message": "Course added.", "course": course.to_dict()}), 201


@governance_bp.route("/courses/<int:course_id>", methods=["PUT"])
@require_roles("admin")
def update_course(course_id):
    course = db.session.get(Course, course_id)
    if not course:
        return build_error_response("Course not found.", 404, "COURSE_NOT_FOUND")

    body = safe_json_body()
    if "code" in body and str(body["code"]).strip():
        new_code = str(body["code"]).strip().upper()
        dup = Course.query.filter(Course.code == new_code, Course.id != course.id).first()
        if dup:
            return build_error_response(f"Course code '{new_code}' is already taken.", 409)
        course.code = new_code
    if "name" in body and str(body["name"]).strip():
        course.name = str(body["name"]).strip()
    if "description" in body:
        course.description = str(body["description"]).strip()
    if "department" in body:
        course.department = str(body["department"]).strip()
    if "credits" in body:
        course.credits = parse_positive_int(body["credits"], "credits")
    if "semester" in body:
        course.semester = str(body["semester"]).strip()
    if "status" in body:
        course.status = str(body["status"]).strip()

    safe_db_commit(db, "update course")
    purge_cache_prefixes("admin:", "exams:", "courses:")
    return jsonify({"message": "Course updated.", "course": course.to_dict()}), 200


@governance_bp.route("/courses/<int:course_id>", methods=["DELETE"])
@require_roles("admin")
def delete_course(course_id):
    course = db.session.get(Course, course_id)
    if not course:
        return build_error_response("Course not found.", 404, "COURSE_NOT_FOUND")

    db.session.delete(course)
    safe_db_commit(db, "delete course")
    purge_cache_prefixes("admin:", "exams:", "courses:")
    return jsonify({"message": "Course removed."}), 200


@governance_bp.route("/examinations", methods=["GET"])
@require_roles("admin")
def list_examinations():
    cached = fetch_cached("exams:admin_list")
    if cached:
        return jsonify({"examinations": cached, "cached": True}), 200

    rows = Examination.query.order_by(Examination.created_at.desc()).all()
    out = [e.to_dict(include_details=True) for e in rows]
    store_cached("exams:admin_list", out, timeout=90)
    return jsonify({"examinations": out, "cached": False}), 200


@governance_bp.route("/examinations", methods=["POST"])
@require_roles("admin")
def create_examination():
    body = safe_json_body()
    cid = body.get("course_id")
    name = (body.get("name") or "").strip()
    etype = (body.get("exam_type") or "Viva").strip()
    dur = parse_positive_int(body.get("duration"), "duration", default=30)
    max_m = float(body.get("max_marks") or 100.0)
    pass_m = float(body.get("passing_marks") or 40.0)
    instr = (body.get("instructions") or "").strip()

    sc_start = (body.get("slot_creation_start") or "").strip()
    sc_end = (body.get("slot_creation_end") or "").strip()
    sb_start = (body.get("slot_booking_start") or "").strip()
    sb_end = (body.get("slot_booking_end") or "").strip()
    status = (body.get("status") or "Draft").strip()
    sc_open = bool(body.get("slot_creation_open", status == "Slot Creation"))
    sb_open = bool(body.get("slot_booking_open", status == "Booking Open"))

    if not cid or not name:
        return build_error_response("Course and examination name are required.", 400)
    if not db.session.get(Course, parse_positive_int(cid, "course_id")):
        return build_error_response("Course not found.", 404, "COURSE_NOT_FOUND")
    if not (sc_start and sc_end and sb_start and sb_end):
        return build_error_response("Slot creation and booking start/end dates are required.", 400)

    exam = Examination(
        course_id=int(cid),
        name=name,
        exam_type=etype,
        duration=dur,
        max_marks=max_m,
        passing_marks=pass_m,
        instructions=instr or "Join 5 minutes before the scheduled start time with valid ID.",
        slot_creation_start=sc_start,
        slot_creation_end=sc_end,
        slot_booking_start=sb_start,
        slot_booking_end=sb_end,
        status=status,
        slot_creation_open=sc_open,
        slot_booking_open=sb_open,
    )
    db.session.add(exam)
    db.session.flush()

    for ex_id in body.get("examiner_ids") or []:
        fac = db.session.get(User, int(ex_id))
        if fac and fac.role == "examiner":
            db.session.add(ExaminerAssignment(examination_id=exam.id, examiner_id=fac.id))

    for r in body.get("rubrics") or []:
        if r.get("criterion_name"):
            db.session.add(
                ExaminationRubric(
                    examination_id=exam.id,
                    criterion_name=r["criterion_name"].strip(),
                    max_marks=float(r.get("max_marks", 25)),
                    weightage=float(r.get("weightage", 25)),
                    description=(r.get("description") or "").strip(),
                )
            )

    safe_db_commit(db, "create examination")
    purge_cache_prefixes("admin:", "exams:", "rubrics:", "slots:")
    return jsonify({"message": "Examination created.", "examination": exam.to_dict()}), 201


@governance_bp.route("/examinations/<int:exam_id>", methods=["PUT"])
@require_roles("admin")
def update_examination(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    body = safe_json_body()
    if "course_id" in body and body["course_id"]:
        exam.course_id = parse_positive_int(body["course_id"], "course_id")
    if "name" in body and str(body["name"]).strip():
        exam.name = str(body["name"]).strip()
    if "exam_type" in body and str(body["exam_type"]).strip():
        exam.exam_type = str(body["exam_type"]).strip()
    if "duration" in body:
        exam.duration = parse_positive_int(body["duration"], "duration")
    if "max_marks" in body:
        exam.max_marks = float(body["max_marks"])
    if "passing_marks" in body:
        exam.passing_marks = float(body["passing_marks"])
    if "instructions" in body:
        exam.instructions = str(body["instructions"]).strip()
    if "slot_creation_start" in body:
        exam.slot_creation_start = str(body["slot_creation_start"]).strip()
    if "slot_creation_end" in body:
        exam.slot_creation_end = str(body["slot_creation_end"]).strip()
    if "slot_booking_start" in body:
        exam.slot_booking_start = str(body["slot_booking_start"]).strip()
    if "slot_booking_end" in body:
        exam.slot_booking_end = str(body["slot_booking_end"]).strip()
    if "status" in body:
        exam.status = str(body["status"]).strip()
    if "slot_creation_open" in body:
        exam.slot_creation_open = bool(body["slot_creation_open"])
    if "slot_booking_open" in body:
        exam.slot_booking_open = bool(body["slot_booking_open"])
    if "results_published" in body:
        exam.results_published = bool(body["results_published"])

    if "examiner_ids" in body and isinstance(body["examiner_ids"], list):
        ExaminerAssignment.query.filter_by(examination_id=exam.id).delete()
        for ex_id in body["examiner_ids"]:
            fac = db.session.get(User, int(ex_id))
            if fac and fac.role == "examiner":
                db.session.add(ExaminerAssignment(examination_id=exam.id, examiner_id=fac.id))

    safe_db_commit(db, "update examination")
    purge_cache_prefixes("admin:", "exams:", "rubrics:", "slots:")
    return jsonify({"message": "Examination updated.", "examination": exam.to_dict()}), 200


@governance_bp.route("/examinations/<int:exam_id>", methods=["DELETE"])
@require_roles("admin")
def delete_examination(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    db.session.delete(exam)
    safe_db_commit(db, "delete examination")
    purge_cache_prefixes("admin:", "exams:", "rubrics:", "slots:")
    return jsonify({"message": "Examination deleted."}), 200


@governance_bp.route("/examinations/<int:exam_id>/toggle-slot-creation", methods=["POST"])
@require_roles("admin")
def toggle_slot_creation(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    body = safe_json_body()
    exam.slot_creation_open = bool(body["open"]) if "open" in body else (not exam.slot_creation_open)

    if exam.slot_creation_open and exam.status == "Draft":
        exam.status = "Slot Creation"
    elif not exam.slot_creation_open and exam.status == "Slot Creation" and not exam.slot_booking_open:
        exam.status = "Draft"

    safe_db_commit(db, "toggle slot creation")
    purge_cache_prefixes("admin:", "exams:", "slots:")
    label = "opened" if exam.slot_creation_open else "closed"
    return jsonify({
        "message": f"Slot creation {label} for '{exam.name}'.",
        "examination": exam.to_dict(),
    }), 200


@governance_bp.route("/examinations/<int:exam_id>/toggle-slot-booking", methods=["POST"])
@require_roles("admin")
def toggle_slot_booking(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    body = safe_json_body()
    exam.slot_booking_open = bool(body["open"]) if "open" in body else (not exam.slot_booking_open)

    if exam.slot_booking_open:
        exam.status = "Booking Open"
    elif not exam.slot_booking_open and exam.status == "Booking Open":
        exam.status = "Closed"

    safe_db_commit(db, "toggle slot booking")
    purge_cache_prefixes("admin:", "exams:", "slots:")
    label = "opened" if exam.slot_booking_open else "closed"
    return jsonify({
        "message": f"Slot booking {label} for '{exam.name}'.",
        "examination": exam.to_dict(),
    }), 200


@governance_bp.route("/examinations/<int:exam_id>/publish-results", methods=["POST"])
@require_roles("admin")
def publish_examination_results(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    body = safe_json_body()
    publish = bool(body.get("publish", True))
    exam.results_published = publish

    notified = 0
    if publish:
        exam.status = "Completed"
        exam.slot_creation_open = False
        exam.slot_booking_open = False

        evals = Evaluation.query.filter_by(examination_id=exam.id).all()
        for ev in evals:
            ev.status = "Published"
            if ev.student:
                db.session.add(
                    Notification(
                        user_id=ev.student.id,
                        title=f"Results Out: {exam.name}",
                        message=f"Your marks for '{exam.name}': {ev.total_marks} / {exam.max_marks}. Remarks: {ev.remarks or 'Good.'}",
                        notif_type="result",
                        action_url=f"/api/student/bookings/{ev.booking_id}/scorecard",
                    )
                )
                deliver_email_safe(
                    ev.student.email,
                    f"Result Published: {exam.name}",
                    f"<p>Hello {ev.student.name},</p><p>Your result for <strong>{exam.name}</strong> is published.</p>"
                    f"<p><strong>Marks:</strong> {ev.total_marks} / {exam.max_marks}</p><p><strong>Remarks:</strong> {ev.remarks}</p>",
                )
                notified += 1

    safe_db_commit(db, "publish results")
    purge_cache_prefixes("admin:", "exams:", "slots:")
    msg = f"Results published for '{exam.name}' ({notified} notified)." if publish else f"Results unpublished for '{exam.name}'."
    return jsonify({"message": msg, "examination": exam.to_dict()}), 200


@governance_bp.route("/examinations/<int:exam_id>/rubrics", methods=["GET"])
@require_roles("admin", "examiner", "student")
def list_exam_rubrics(exam_id):
    key = f"rubrics:exam:{exam_id}"
    cached = fetch_cached(key)
    if cached is not None:
        return jsonify({"rubrics": cached, "cached": True}), 200

    exam = db.session.get(Examination, exam_id)
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    rows = [r.to_dict() for r in exam.rubrics]
    store_cached(key, rows, timeout=180)
    return jsonify({"rubrics": rows, "cached": False}), 200


@governance_bp.route("/examinations/<int:exam_id>/rubrics", methods=["POST"])
@require_roles("admin")
def create_exam_rubric(exam_id):
    exam = db.session.get(Examination, exam_id)
    if not exam:
        return build_error_response("Examination not found.", 404, "EXAM_NOT_FOUND")

    body = safe_json_body()
    cname = (body.get("criterion_name") or "").strip()
    max_m = float(body.get("max_marks") or 0)
    wt = float(body.get("weightage") or 0)
    desc = (body.get("description") or "").strip()

    if not cname or max_m <= 0:
        return build_error_response("Criterion name and positive max marks are required.", 400)

    rubric = ExaminationRubric(
        examination_id=exam.id,
        criterion_name=cname,
        max_marks=max_m,
        weightage=wt,
        description=desc,
    )
    db.session.add(rubric)
    safe_db_commit(db, "create rubric")
    purge_cache_prefixes(f"rubrics:exam:{exam_id}", "exams:")
    return jsonify({"message": "Rubric added.", "rubric": rubric.to_dict()}), 201


@governance_bp.route("/rubrics/<int:rubric_id>", methods=["PUT"])
@require_roles("admin")
def update_exam_rubric(rubric_id):
    rubric = db.session.get(ExaminationRubric, rubric_id)
    if not rubric:
        return build_error_response("Rubric not found.", 404, "RUBRIC_NOT_FOUND")

    body = safe_json_body()
    if "criterion_name" in body and str(body["criterion_name"]).strip():
        rubric.criterion_name = str(body["criterion_name"]).strip()
    if "max_marks" in body:
        rubric.max_marks = float(body["max_marks"])
    if "weightage" in body:
        rubric.weightage = float(body["weightage"])
    if "description" in body:
        rubric.description = str(body["description"]).strip()

    safe_db_commit(db, "update rubric")
    purge_cache_prefixes(f"rubrics:exam:{rubric.examination_id}", "exams:")
    return jsonify({"message": "Rubric updated.", "rubric": rubric.to_dict()}), 200


@governance_bp.route("/rubrics/<int:rubric_id>", methods=["DELETE"])
@require_roles("admin")
def delete_exam_rubric(rubric_id):
    rubric = db.session.get(ExaminationRubric, rubric_id)
    if not rubric:
        return build_error_response("Rubric not found.", 404, "RUBRIC_NOT_FOUND")

    eid = rubric.examination_id
    db.session.delete(rubric)
    safe_db_commit(db, "delete rubric")
    purge_cache_prefixes(f"rubrics:exam:{eid}", "exams:")
    return jsonify({"message": "Rubric deleted."}), 200


@governance_bp.route("/examiners", methods=["GET"])
@require_roles("admin")
def list_examiners():
    rows = User.query.filter_by(role="examiner").order_by(User.name.asc()).all()
    out = []
    for ex in rows:
        item = ex.to_dict()
        item["assigned_exams_count"] = ExaminerAssignment.query.filter_by(examiner_id=ex.id).count()
        item["slots_count"] = ExaminationSlot.query.filter_by(examiner_id=ex.id).count()
        item["evaluations_count"] = Evaluation.query.filter_by(examiner_id=ex.id).count()
        out.append(item)
    return jsonify({"examiners": out}), 200


@governance_bp.route("/examiners", methods=["POST"])
@require_roles("admin")
def create_examiner():
    body = safe_json_body()
    name = (body.get("name") or "").strip()
    email = (body.get("email") or "").strip().lower()
    uname = (body.get("username") or "").strip().lower() or (email.split("@")[0] if email else "")
    pwd = body.get("password") or "examiner123"
    contact = (body.get("contact_details") or "").strip()
    dept = (body.get("department") or "Computer Science").strip()
    desig = (body.get("designation") or "Assistant Professor").strip()
    spec = (body.get("specialization") or "").strip()
    status = (body.get("status") or "Active").strip()

    if not name or not email:
        return build_error_response("Name and email are required.", 400)
    if len(str(pwd)) < 6:
        return build_error_response("Password must be at least 6 characters.", 400)

    if User.query.filter((User.email == email) | (User.username == uname)).first():
        return build_error_response("User with this email or username already exists.", 409)

    exm = User(
        name=name,
        email=email,
        username=uname,
        role="examiner",
        contact_details=contact,
        department=dept,
        designation=desig,
        specialization=spec,
        status=status,
    )
    exm.set_password(str(pwd))
    db.session.add(exm)
    db.session.flush()

    for eid in body.get("examination_ids") or []:
        if db.session.get(Examination, int(eid)):
            db.session.add(ExaminerAssignment(examination_id=int(eid), examiner_id=exm.id))

    safe_db_commit(db, "create examiner")
    purge_cache_prefixes("admin:", "exams:")
    return jsonify({"message": "Examiner added.", "examiner": exm.to_dict()}), 201


@governance_bp.route("/examiners/<int:examiner_id>", methods=["PUT"])
@require_roles("admin")
def update_examiner(examiner_id):
    exm = User.query.filter_by(id=examiner_id, role="examiner").first()
    if not exm:
        return build_error_response("Examiner not found.", 404)

    body = safe_json_body()
    if "name" in body and str(body["name"]).strip():
        exm.name = str(body["name"]).strip()
    if "contact_details" in body:
        exm.contact_details = str(body["contact_details"]).strip()
    if "department" in body:
        exm.department = str(body["department"]).strip()
    if "designation" in body:
        exm.designation = str(body["designation"]).strip()
    if "specialization" in body:
        exm.specialization = str(body["specialization"]).strip()
    if "status" in body:
        exm.status = str(body["status"]).strip()
    if body.get("password"):
        exm.set_password(str(body["password"]))

    safe_db_commit(db, "update examiner")
    purge_cache_prefixes("admin:", "exams:")
    return jsonify({"message": "Examiner updated.", "examiner": exm.to_dict()}), 200


@governance_bp.route("/examiners/<int:examiner_id>", methods=["DELETE"])
@require_roles("admin")
def delete_examiner(examiner_id):
    exm = User.query.filter_by(id=examiner_id, role="examiner").first()
    if not exm:
        return build_error_response("Examiner not found.", 404)

    db.session.delete(exm)
    safe_db_commit(db, "delete examiner")
    purge_cache_prefixes("admin:", "exams:")
    return jsonify({"message": "Examiner removed."}), 200


@governance_bp.route("/students", methods=["GET"])
@require_roles("admin")
def list_students():
    rows = User.query.filter_by(role="student").order_by(User.created_at.desc()).all()
    out = []
    for st in rows:
        item = st.to_dict()
        item["bookings_count"] = Booking.query.filter_by(student_id=st.id).count()
        item["evaluations_count"] = Evaluation.query.filter_by(student_id=st.id).count()
        out.append(item)
    return jsonify({"students": out}), 200


@governance_bp.route("/students/<int:student_id>", methods=["PUT"])
@require_roles("admin")
def update_student(student_id):
    st = User.query.filter_by(id=student_id, role="student").first()
    if not st:
        return build_error_response("Student not found.", 404)

    body = safe_json_body()
    if "status" in body:
        st.status = body["status"]
    if "department" in body:
        st.department = body["department"]
    if "roll_number" in body:
        st.roll_number = body["roll_number"]
    safe_db_commit(db, "update student")
    return jsonify({"message": "Student updated.", "student": st.to_dict()}), 200


@governance_bp.route("/slots", methods=["GET"])
@require_roles("admin")
def list_all_slots():
    eid = request.args.get("examination_id", type=int)
    exm_id = request.args.get("examiner_id", type=int)

    q = ExaminationSlot.query
    if eid:
        q = q.filter_by(examination_id=eid)
    if exm_id:
        q = q.filter_by(examiner_id=exm_id)

    rows = q.order_by(ExaminationSlot.date.asc(), ExaminationSlot.start_time.asc()).all()
    return jsonify({"slots": [s.to_dict(include_bookings=True) for s in rows]}), 200


@governance_bp.route("/slots/<int:slot_id>/reschedule", methods=["PUT"])
@require_roles("admin")
def admin_reschedule_slot(slot_id):
    slot = db.session.get(ExaminationSlot, slot_id)
    if not slot:
        return build_error_response("Slot not found.", 404)

    body = safe_json_body()
    prev_slot_str = f"{slot.date} ({slot.start_time}-{slot.end_time})"

    if "date" in body and str(body["date"]).strip():
        slot.date = str(body["date"]).strip()
    if "start_time" in body and str(body["start_time"]).strip():
        slot.start_time = str(body["start_time"]).strip()
    if "end_time" in body and str(body["end_time"]).strip():
        slot.end_time = str(body["end_time"]).strip()
    if "meeting_link" in body:
        slot.meeting_link = str(body["meeting_link"]).strip()
    if "venue" in body:
        slot.venue = str(body["venue"]).strip()
    if "max_capacity" in body:
        slot.max_capacity = parse_positive_int(body["max_capacity"], "max_capacity")
        slot.recalculate_seats()
    if "status" in body:
        slot.status = str(body["status"]).strip()

    if "examiner_id" in body and body["examiner_id"]:
        new_ex = User.query.filter_by(id=int(body["examiner_id"]), role="examiner").first()
        if not new_ex:
            return build_error_response("Examiner not found.", 404)
        slot.examiner_id = new_ex.id
        if not ExaminerAssignment.query.filter_by(examination_id=slot.examination_id, examiner_id=new_ex.id).first():
            db.session.add(ExaminerAssignment(examination_id=slot.examination_id, examiner_id=new_ex.id))

    for bk in slot.bookings:
        if bk.status == "Booked":
            bk.rescheduled_by_admin = True
            bk.admin_notes = body.get("reason") or f"Updated from {prev_slot_str} to {slot.date} ({slot.start_time}-{slot.end_time})."
            db.session.add(
                Notification(
                    user_id=bk.student_id,
                    title="Examination Slot Updated",
                    message=(
                        f"Your slot for '{slot.examination.name}' is now on {slot.date} "
                        f"({slot.start_time}-{slot.end_time}) with {slot.examiner.name if slot.examiner else ''}."
                    ),
                    notif_type="booking",
                )
            )

    safe_db_commit(db, "reschedule slot")
    purge_cache_prefixes("admin:", "exams:", "slots:")
    return jsonify({"message": "Slot updated.", "slot": slot.to_dict(include_bookings=True)}), 200


@governance_bp.route("/bookings", methods=["GET"])
@require_roles("admin")
def list_all_bookings():
    eid = request.args.get("examination_id", type=int)
    st = request.args.get("status")
    q = Booking.query
    if eid:
        q = q.filter_by(examination_id=eid)
    if st:
        q = q.filter_by(status=st)

    rows = q.order_by(Booking.booking_date.desc()).all()
    return jsonify({"bookings": [b.to_dict() for b in rows]}), 200


@governance_bp.route("/bookings/<int:booking_id>/reschedule", methods=["PUT"])
@require_roles("admin")
def admin_reschedule_booking(booking_id):
    bk = db.session.get(Booking, booking_id)
    if not bk:
        return build_error_response("Booking not found.", 404)

    body = safe_json_body()
    target_id = body.get("new_slot_id")
    reason = (body.get("reason") or "Rescheduled by Admin.").strip()

    if not target_id:
        return build_error_response("new_slot_id is required.", 400)

    new_slot = db.session.get(ExaminationSlot, parse_positive_int(target_id, "new_slot_id"))
    if not new_slot:
        return build_error_response("Target slot not found.", 404)
    if new_slot.examination_id != bk.examination_id:
        return build_error_response("Target slot belongs to a different examination.", 400)
    if new_slot.available_seats <= 0 and new_slot.id != bk.slot_id:
        return build_error_response("Target slot is full.", 400)

    old_slot = bk.slot
    bk.slot_id = new_slot.id
    bk.rescheduled_by_admin = True
    bk.admin_notes = reason
    if bk.status == "Cancelled":
        bk.status = "Booked"

    db.session.flush()
    if old_slot:
        old_slot.recalculate_seats()
    new_slot.recalculate_seats()

    if bk.evaluation:
        bk.evaluation.examiner_id = new_slot.examiner_id

    db.session.add(
        Notification(
            user_id=bk.student_id,
            title=f"Booking Rescheduled: {bk.examination.name}",
            message=(
                f"Your booking was moved to {new_slot.date} ({new_slot.start_time}-{new_slot.end_time}) "
                f"with {new_slot.examiner.name if new_slot.examiner else ''}. Note: {reason}"
            ),
            notif_type="booking",
        )
    )
    safe_db_commit(db, "reschedule booking")
    purge_cache_prefixes("admin:", "exams:", "slots:")
    return jsonify({"message": "Booking rescheduled.", "booking": bk.to_dict()}), 200


@governance_bp.route("/search", methods=["GET"])
@require_roles("admin")
def admin_search():
    q = (request.args.get("q") or "").strip().lower()
    cat = (request.args.get("category") or "all").strip().lower()

    st_list = []
    exm_list = []
    ex_list = []
    bk_list = []

    if cat in ("all", "students"):
        for s in User.query.filter_by(role="student").all():
            if not q or q in s.name.lower() or q in s.email.lower() or q in (s.roll_number or "").lower() or q in (s.department or "").lower():
                st_list.append(s.to_dict())

    if cat in ("all", "examiners"):
        for e in User.query.filter_by(role="examiner").all():
            if not q or q in e.name.lower() or q in e.email.lower() or q in (e.department or "").lower() or q in (e.specialization or "").lower():
                exm_list.append(e.to_dict())

    if cat in ("all", "examinations"):
        for ex in Examination.query.all():
            if (
                not q
                or q in ex.name.lower()
                or q in ex.exam_type.lower()
                or q in ex.status.lower()
                or (ex.course and (q in ex.course.code.lower() or q in ex.course.name.lower()))
            ):
                ex_list.append(ex.to_dict(include_details=True))

    if cat in ("all", "bookings"):
        for b in Booking.query.order_by(Booking.booking_date.desc()).all():
            bd = b.to_dict()
            if (
                not q
                or q in bd["student_name"].lower()
                or q in bd["student_email"].lower()
                or q in bd["student_roll_number"].lower()
                or q in bd["examination_name"].lower()
                or q in bd["examiner_name"].lower()
                or q in bd["status"].lower()
                or q in bd["slot_date"].lower()
            ):
                bk_list.append(bd)

    return jsonify({
        "query": q,
        "students": st_list,
        "examiners": exm_list,
        "examinations": ex_list,
        "bookings": bk_list,
    }), 200


@governance_bp.route("/jobs/daily-reminder", methods=["POST"])
@require_roles("admin")
def trigger_daily_reminder_job():
    info = dispatch_background_job(dispatch_daily_reminders, triggered_by="admin")
    return jsonify({"message": "Daily reminder job finished.", "dispatch": info}), 200


@governance_bp.route("/jobs/monthly-report", methods=["POST"])
@require_roles("admin")
def trigger_monthly_report_job():
    info = dispatch_background_job(compile_monthly_report, triggered_by="admin")
    return jsonify({"message": "Monthly report generated.", "dispatch": info}), 200


@governance_bp.route("/jobs/logs", methods=["GET"])
@require_roles("admin")
def get_job_logs():
    rows = JobExecutionLog.query.order_by(JobExecutionLog.created_at.desc()).limit(30).all()
    return jsonify({"logs": [r.to_dict() for r in rows]}), 200


@governance_bp.route("/reports/download/<path:filename>", methods=["GET"])
def download_admin_report(filename):
    return send_from_directory(ServerSettings.REPORTS_FOLDER, filename, as_attachment=True)
