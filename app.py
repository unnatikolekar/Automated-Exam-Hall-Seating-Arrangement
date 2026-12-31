"""Main Flask application for the Automated Exam Hall Seating Arrangement System."""
import os
import sqlite3
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, send_file
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from config import Config
from database import get_db_connection, init_db
from imports.csv_import import parse_csv_students
from imports.pdf_import import parse_pdf_students
from services import student_service, subject_service, allocation_service, report_service


app = Flask(__name__)
app.config.from_object(Config)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
os.makedirs(app.config["REPORT_FOLDER"], exist_ok=True)
init_db()


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "admin_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"success": False, "message": "Authentication required."}), 401
            flash("Please log in to access the examination management system.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper


def _allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]


# ==============================================================================
# AUTHENTICATION ROUTES
# ==============================================================================

@app.route("/")
def index():
    if "admin_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "admin_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email and password are required.", "danger")
            return render_template("login.html")

        conn = get_db_connection()
        admin = conn.execute("SELECT * FROM Admin WHERE email = ?", (email,)).fetchone()
        conn.close()

        if admin and check_password_hash(admin["password_hash"], password):
            session["admin_id"] = admin["id"]
            session["admin_name"] = admin["full_name"]
            session["admin_email"] = admin["email"]
            flash(f"Welcome back, {admin['full_name']}.", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email address or password.", "danger")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if "admin_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not full_name or not email or not password:
            flash("All fields are required.", "danger")
            return render_template("register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("register.html")

        pw_hash = generate_password_hash(password)
        conn = get_db_connection()
        try:
            conn.execute(
                "INSERT INTO Admin (full_name, email, password_hash) VALUES (?, ?, ?)",
                (full_name, email, pw_hash),
            )
            conn.commit()
            conn.close()
            flash("Account created successfully! Please log in.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            conn.close()
            flash("An administrator account with this email already exists.", "danger")

    return render_template("register.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ==============================================================================
# DASHBOARD & UTILIZATION
# ==============================================================================

@app.route("/dashboard")
@login_required
def dashboard():
    stats = allocation_service.get_dashboard_and_utilization(session["admin_id"])
    return render_template("dashboard.html", stats=stats, active_page="dashboard")


@app.route("/utilization")
@login_required
def utilization():
    exam_id = request.args.get("exam_id", type=int)
    admin_id = session["admin_id"]
    exams = allocation_service.get_examinations(admin_id)
    stats = allocation_service.get_dashboard_and_utilization(admin_id, exam_id)
    return render_template(
        "utilization.html",
        stats=stats,
        exams=exams,
        selected_exam_id=stats["selected_exam"]["id"] if stats["selected_exam"] else None,
        active_page="utilization",
    )


# ==============================================================================
# CLASS MANAGEMENT
# ==============================================================================

@app.route("/classes", methods=["GET", "POST"])
@login_required
def classes():
    admin_id = session["admin_id"]
    if request.method == "POST":
        res = student_service.create_class(
            admin_id,
            request.form.get("branch", ""),
            request.form.get("semester", ""),
            request.form.get("section", ""),
            request.form.get("class_name", ""),
        )
        flash(res["message"], "success" if res["success"] else "danger")
        return redirect(url_for("classes"))

    class_list = student_service.get_classes(admin_id)
    return render_template("classes.html", classes=class_list, active_page="classes")


@app.route("/classes/delete/<int:class_id>", methods=["POST"])
@login_required
def delete_class(class_id):
    res = student_service.delete_class(session["admin_id"], class_id)
    flash(res["message"], "info")
    return redirect(url_for("classes"))


# ==============================================================================
# STUDENT MANAGEMENT & CSV/PDF UPLOAD
# ==============================================================================

@app.route("/students")
@login_required
def students():
    admin_id = session["admin_id"]
    search = request.args.get("search", "").strip()
    branch = request.args.get("branch", "").strip()
    semester = request.args.get("semester", "").strip()
    section = request.args.get("section", "").strip()

    student_list = student_service.get_students(admin_id, search, branch, semester, section)
    class_list = student_service.get_classes(admin_id)
    subjects, _ = subject_service.get_subjects(admin_id)

    branches = sorted({c["branch"] for c in class_list} | {s["branch"] for s in student_list})
    return render_template(
        "students.html",
        students=student_list,
        classes=class_list,
        subjects=subjects,
        branches=branches,
        filters={"search": search, "branch": branch, "semester": semester, "section": section},
        active_page="students",
    )


@app.route("/students/add", methods=["POST"])
@login_required
def add_student():
    admin_id = session["admin_id"]
    subject_ids = request.form.getlist("subject_ids")
    res = student_service.add_student(
        admin_id,
        request.form.get("usn", ""),
        request.form.get("name", ""),
        request.form.get("branch", ""),
        request.form.get("semester", ""),
        request.form.get("section", ""),
        subject_ids=subject_ids,
    )
    flash(res["message"], "success" if res["success"] else "danger")
    return redirect(url_for("students"))


@app.route("/students/edit/<int:student_id>", methods=["POST"])
@login_required
def edit_student(student_id):
    admin_id = session["admin_id"]
    subject_ids = request.form.getlist("subject_ids")
    res = student_service.update_student(
        admin_id,
        student_id,
        request.form.get("usn", ""),
        request.form.get("name", ""),
        request.form.get("branch", ""),
        request.form.get("semester", ""),
        request.form.get("section", ""),
        subject_ids=subject_ids if "subject_ids" in request.form else None,
    )
    flash(res["message"], "success" if res["success"] else "danger")
    return redirect(url_for("students"))


@app.route("/students/delete/<int:student_id>", methods=["POST"])
@login_required
def delete_student(student_id):
    res = student_service.delete_student(session["admin_id"], student_id)
    flash(res["message"], "info")
    return redirect(url_for("students"))



@app.route("/students/delete-all", methods=["POST"])
@login_required
def delete_all_students():
    admin_id = session["admin_id"]

    res = student_service.delete_all_students(admin_id)

    flash(res["message"], "success" if res["success"] else "danger")
    return redirect(url_for("students"))


@app.route("/students/template")
@login_required
def download_student_template():
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    template_path = os.path.join(app.config["UPLOAD_FOLDER"], "student_import_template.csv")
    with open(template_path, "w", encoding="utf-8") as f:
        f.write("USN,Name,Branch,Semester,Section\n")
    return send_file(template_path, as_attachment=True, download_name="student_import_template.csv")


@app.route("/api/students/upload", methods=["POST"])
@login_required
def api_upload_students():
    admin_id = session["admin_id"]
    if "file" not in request.files:
        return jsonify({"success": False, "message": "No file selected."}), 400

    file = request.files["file"]
    if not file.filename or not _allowed_file(file.filename):
        return jsonify({"success": False, "message": "Invalid file type. Only CSV and PDF files are supported."}), 400

    filename = secure_filename(f"admin_{admin_id}_{file.filename}")
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    file.save(filepath)

    existing_usns = student_service.get_existing_usns(admin_id)
    ext = filename.rsplit(".", 1)[1].lower()
    if ext == "csv":
        parsed = parse_csv_students(filepath, existing_usns)
    else:
        parsed = parse_pdf_students(filepath, existing_usns)

    if parsed["error"]:
        return jsonify({"success": False, "message": parsed["error"]}), 400

    return jsonify({
        "success": True,
        "records": parsed["records"],
        "summary": parsed["summary"],
    })


@app.route("/api/students/confirm-import", methods=["POST"])
@login_required
def api_confirm_import():
    admin_id = session["admin_id"]
    data = request.get_json(silent=True) or {}
    records = data.get("records", [])
    if not records:
        return jsonify({"success": False, "message": "No valid records provided to import."}), 400

    res = student_service.bulk_import_students(admin_id, records)
    return jsonify({
        "success": True,
        "message": f"Imported {res['inserted']} student(s). Skipped {res['skipped']} duplicate/invalid record(s).",
        **res,
    })


# ==============================================================================
# SUBJECT MANAGEMENT (COMMON SUBJECTS & BRANCH MAPPINGS)
# ==============================================================================


@app.route("/subjects", methods=["GET", "POST"])
@login_required
def subjects():
    admin_id = session["admin_id"]

    if request.method == "POST":
        res = subject_service.create_subject(
            admin_id,
            request.form.get("subject_name", ""),
        )

        flash(
            res["message"],
            "success" if res["success"] else "danger"
        )
        return redirect(url_for("subjects"))

    subject_list, mappings = subject_service.get_subjects(admin_id)
    classes = student_service.get_classes(admin_id)

    branches = sorted({
        c["branch"].strip().upper()
        for c in classes if c["branch"]
    })

    return render_template(
        "subjects.html",
        subjects=subject_list,
        mappings=mappings,
        classes=classes,
        branches=branches,
        active_page="subjects",
    )


@app.route("/subjects/delete/<int:subject_id>", methods=["POST"])
@login_required
def delete_subject(subject_id):
    res = subject_service.delete_subject(session["admin_id"], subject_id)
    flash(res["message"], "info")
    return redirect(url_for("subjects"))




@app.route("/subjects/mapping/add", methods=["POST"])
@login_required
def add_subject_mapping():
    admin_id = session["admin_id"]

    res = subject_service.add_subject_mapping(
        admin_id,
        request.form.get("subject_id"),
        request.form.get("branch", ""),
        request.form.get("semester", ""),
        request.form.get("subject_code", ""),
    )

    flash(
        res["message"],
        "success" if res["success"] else "danger"
    )

    return redirect(url_for("subjects"))


@app.route("/subjects/mapping/delete/<int:mapping_id>", methods=["POST"])
@login_required
def delete_subject_mapping(mapping_id):
    res = subject_service.delete_subject_mapping(session["admin_id"], mapping_id)
    flash(res["message"], "info")
    return redirect(url_for("subjects"))


@app.route("/subjects/assign-class", methods=["POST"])
@login_required
def assign_subject_to_class():
    class_id = request.form.get("class_id")
    subject_id = request.form.get("subject_id")
    if class_id and subject_id:
        res = subject_service.assign_subject_to_class_students(session["admin_id"], class_id, subject_id)
        flash(f"Associated {res['count']} student(s) in the selected class with this subject.", "success")
    return redirect(url_for("subjects"))


# ==============================================================================
# EXAMINATION MANAGEMENT
# ==============================================================================

@app.route("/examinations", methods=["GET", "POST"])
@login_required
def examinations():
    admin_id = session["admin_id"]

    if request.method == "POST":
        exam_name = request.form.get("exam_name", "")
        exam_date = request.form.get("exam_date", "")
        session_time = request.form.get("session", "")

        selected_class_ids = request.form.getlist("class_ids")
        pairs = []

        for cid in selected_class_ids:
            sub_id = request.form.get(f"subject_for_class_{cid}")
            if sub_id:
                pairs.append((cid, sub_id))

        res = allocation_service.create_examination(
            admin_id, exam_name, exam_date, session_time, pairs
        )
        flash(res["message"], "success" if res["success"] else "danger")
        return redirect(url_for("examinations"))

    exams = allocation_service.get_examinations(admin_id)
    classes = student_service.get_classes(admin_id)
    subjects, _ = subject_service.get_subjects(admin_id)

    # Prepare a separate subject list for each class
    class_subjects = {}

    for c in classes:
        cd = dict(c)
        branch = str(cd.get("branch", "")).strip().upper()
        semester = str(cd.get("semester", "")).strip()

        available_subjects = []

        for s in subjects:
            sd = dict(s)
            mappings = sd.get("mappings", [])

            # Subjects without mappings are treated as common subjects
            if not mappings:
                sd["display_code"] = sd.get("common_code", "")
                available_subjects.append(sd)
                continue

            # Include only mappings matching this class
            for m in mappings:
                mb = str(m.get("branch", "")).strip().upper()
                ms = str(m.get("semester") or "").strip()

                if mb == branch and (not ms or ms == semester):
                    sd["display_code"] = m.get("subject_code", "")
                    available_subjects.append(sd)
                    break

        class_subjects[cd["id"]] = available_subjects

    return render_template(
        "examinations.html",
        examinations=exams,
        classes=classes,
        subjects=subjects,
        class_subjects=class_subjects,
        active_page="examinations",
    )
@app.route("/examinations/delete/<int:exam_id>", methods=["POST"])
@login_required
def delete_examination(exam_id):
    res = allocation_service.delete_examination(
        session["admin_id"], exam_id
    )

    flash(
        res["message"],
        "success" if res["success"] else "danger"
    )
    return redirect(url_for("examinations"))

@app.route("/api/examinations/<int:exam_id>/participants")
@login_required
def api_exam_participants(exam_id):
    participants = allocation_service.get_exam_participants(session["admin_id"], exam_id)
    return jsonify({"success": True, "participants": participants})


# ==============================================================================
# EXAMINATION HALL MANAGEMENT
# ==============================================================================

@app.route("/halls", methods=["GET", "POST"])
@login_required
def halls():
    admin_id = session["admin_id"]
    if request.method == "POST":
        res = allocation_service.create_hall(
            admin_id,
            request.form.get("hall_name", ""),
            request.form.get("hall_number", ""),
            request.form.get("rows", 1),
            request.form.get("columns", 1),
        )
        flash(res["message"], "success" if res["success"] else "danger")
        return redirect(url_for("halls"))

    hall_list = allocation_service.get_halls(admin_id)
    return render_template("halls.html", halls=hall_list, active_page="halls")


@app.route("/halls/edit/<int:hall_id>", methods=["POST"])
@login_required
def edit_hall(hall_id):
    res = allocation_service.update_hall(
        session["admin_id"],
        hall_id,
        request.form.get("hall_name", ""),
        request.form.get("hall_number", ""),
        request.form.get("rows", 1),
        request.form.get("columns", 1),
    )
    flash(res["message"], "success" if res["success"] else "danger")
    return redirect(url_for("halls"))


@app.route("/halls/delete/<int:hall_id>", methods=["POST"])
@login_required
def delete_hall(hall_id):
    res = allocation_service.delete_hall(session["admin_id"], hall_id)
    flash(res["message"], "info")
    return redirect(url_for("halls"))


@app.route("/api/halls/<int:hall_id>/seats")
@login_required
def api_hall_seats(hall_id):
    hall, seats = allocation_service.get_hall_seats(session["admin_id"], hall_id)
    if not hall:
        return jsonify({"success": False, "message": "Hall not found."}), 404
    return jsonify({"success": True, "hall": hall, "seats": seats})


@app.route("/api/seats/<int:seat_id>/toggle", methods=["POST"])
@login_required
def api_toggle_seat(seat_id):
    res = allocation_service.toggle_seat_availability(session["admin_id"], seat_id)
    return jsonify(res)


# ==============================================================================
# SEATING ARRANGEMENT & AUTOMATIC REALLOCATION
# ==============================================================================


@app.route("/seating")
@login_required
def seating():
    admin_id = session["admin_id"]

    exams = allocation_service.get_examinations(admin_id)
    halls = allocation_service.get_halls(admin_id)

    selected_exam_id = request.args.get("exam_id", type=int)

    if not selected_exam_id and exams:
        selected_exam_id = exams[0]["id"]

    layout = None

    if selected_exam_id:
        layout = allocation_service.get_seating_layout(
            admin_id, selected_exam_id
        )

    return render_template(
        "seating.html",
        exams=exams,
        halls=halls,
        selected_exam_id=selected_exam_id,
        layout=layout,
        active_page="seating",
    )


@app.route("/api/seating/allocate", methods=["POST"])
@login_required
def api_allocate_seating():
    data = request.get_json(silent=True) or {}

    exam_id = data.get("exam_id")
    hall_id = data.get("hall_id")
    check_diagonal = bool(data.get("check_diagonal", False))
    replace_existing = bool(data.get("replace_existing", False))

    if not exam_id:
        return jsonify({
            "success": False,
            "message": "Please select an examination."
        }), 400

    if not hall_id:
        return jsonify({
            "success": False,
            "message": "Please select an examination hall."
        }), 400

    try:
        exam_id = int(exam_id)
        hall_id = int(hall_id)
    except (ValueError, TypeError):
        return jsonify({
            "success": False,
            "message": "Invalid examination or hall selected."
        }), 400

    res = allocation_service.allocate_examination_seats(
        session["admin_id"],
        exam_id,
        hall_id,
        check_diagonal=check_diagonal,
        replace_existing=replace_existing,
    )

    return jsonify(res)



@app.route("/api/seating/layout/<int:exam_id>")
@login_required
def api_seating_layout(exam_id):
    check_diagonal = request.args.get("check_diagonal", "0") == "1"
    layout = allocation_service.get_seating_layout(session["admin_id"], exam_id, check_diagonal=check_diagonal)
    if not layout:
        return jsonify({"success": False, "message": "Examination not found."}), 404
    return jsonify({"success": True, "layout": layout})


# ==============================================================================
# REPORTS
# ==============================================================================

@app.route("/reports")
@login_required
def reports():
    exams = allocation_service.get_examinations(session["admin_id"])
    return render_template("reports.html", exams=exams, active_page="reports")


@app.route("/reports/download/<report_type>/<fmt>")
@login_required
def download_report(report_type, fmt):
    exam_id = request.args.get("exam_id", type=int)
    admin_id = session["admin_id"]

    valid_types = {"hall_wise", "student_wise", "seat_slips", "exam_wise", "utilization"}
    if report_type not in valid_types:
        flash("Invalid report type.", "danger")
        return redirect(url_for("reports"))

    if report_type != "utilization" and not exam_id:
        flash("Please select an examination for this report.", "warning")
        return redirect(url_for("reports"))

    if fmt == "csv":
        path = report_service.generate_csv_report(admin_id, report_type, exam_id)
        return send_file(path, as_attachment=True, download_name=os.path.basename(path))
    if fmt == "pdf":
        path = report_service.generate_pdf_report(admin_id, report_type, exam_id)
        return send_file(path, as_attachment=True, download_name=os.path.basename(path))

    flash("Unsupported report format.", "danger")
    return redirect(url_for("reports"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)

