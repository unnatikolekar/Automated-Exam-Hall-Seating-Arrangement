"""Examination, Hall, Seating Allocation, and Reallocation service."""
import sqlite3
from database import get_db_connection
from algorithms.graph_coloring import build_seat_graph
from algorithms.backtracking import solve_seating_backtracking
from algorithms.seat_validation import validate_seating_arrangement


# ==============================================================================
# EXAMINATION HALLS & SEATS
# ==============================================================================

def get_halls(admin_id):
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT h.*,
               COUNT(s.id) AS total_seats,
               SUM(CASE WHEN s.is_available = 1 THEN 1 ELSE 0 END) AS available_seats
        FROM Examination_Hall h
        LEFT JOIN Seat s ON s.hall_id = h.id
        WHERE h.admin_id = ?
        GROUP BY h.id
        ORDER BY h.hall_number
        """,
        (admin_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _rebuild_hall_seats(conn, hall_id, rows, columns, unavailable_coords=None):
    unavailable_set = set(unavailable_coords or ())
    conn.execute("DELETE FROM Seat WHERE hall_id = ?", (hall_id,))
    for r in range(1, rows + 1):
        for c in range(1, columns + 1):
            label = f"R{r}-C{c}"
            is_avail = 0 if (r, c) in unavailable_set else 1
            conn.execute(
                """
                INSERT INTO Seat (hall_id, row_num, col_num, seat_label, is_available)
                VALUES (?, ?, ?, ?, ?)
                """,
                (hall_id, r, c, label, is_avail),
            )


def create_hall(admin_id, hall_name, hall_number, rows, columns):
    r = int(rows)
    c = int(columns)
    if r <= 0 or c <= 0:
        return {"success": False, "message": "Rows and columns must be positive integers."}

    conn = get_db_connection()
    try:
        cur = conn.execute(
            """
            INSERT INTO Examination_Hall (admin_id, hall_name, hall_number, rows, columns, total_capacity)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (admin_id, hall_name.strip(), hall_number.strip().upper(), r, c, r * c),
        )
        hall_id = cur.lastrowid
        _rebuild_hall_seats(conn, hall_id, r, c)
        conn.commit()
        conn.close()
        return {"success": True, "id": hall_id, "message": f"Hall {hall_number.upper()} ({r*c} seats) created."}
    except sqlite3.IntegrityError:
        conn.close()
        return {"success": False, "message": f"Hall number '{hall_number.upper()}' already exists."}


def update_hall(admin_id, hall_id, hall_name, hall_number, rows, columns):
    r = int(rows)
    c = int(columns)
    if r <= 0 or c <= 0:
        return {"success": False, "message": "Rows and columns must be positive integers."}

    conn = get_db_connection()
    try:
        existing = conn.execute(
            "SELECT rows, columns FROM Examination_Hall WHERE id = ? AND admin_id = ?",
            (hall_id, admin_id),
        ).fetchone()
        if not existing:
            conn.close()
            return {"success": False, "message": "Hall not found."}

        conn.execute(
            """
            UPDATE Examination_Hall
            SET hall_name = ?, hall_number = ?, rows = ?, columns = ?, total_capacity = ?
            WHERE id = ? AND admin_id = ?
            """,
            (hall_name.strip(), hall_number.strip().upper(), r, c, r * c, hall_id, admin_id),
        )
        if existing["rows"] != r or existing["columns"] != c:
            _rebuild_hall_seats(conn, hall_id, r, c)

        conn.commit()
        conn.close()
        return {"success": True, "message": f"Hall {hall_number.upper()} updated."}
    except sqlite3.IntegrityError:
        conn.close()
        return {"success": False, "message": f"Hall number '{hall_number.upper()}' already exists."}


def delete_hall(admin_id, hall_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM Examination_Hall WHERE id = ? AND admin_id = ?", (hall_id, admin_id))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Examination hall deleted."}


def get_hall_seats(admin_id, hall_id):
    conn = get_db_connection()
    hall = conn.execute(
        "SELECT * FROM Examination_Hall WHERE id = ? AND admin_id = ?",
        (hall_id, admin_id),
    ).fetchone()
    if not hall:
        conn.close()
        return None, []
    seats = conn.execute(
        "SELECT * FROM Seat WHERE hall_id = ? ORDER BY row_num, col_num",
        (hall_id,),
    ).fetchall()
    conn.close()
    return dict(hall), [dict(s) for s in seats]


def toggle_seat_availability(admin_id, seat_id):
    conn = get_db_connection()
    row = conn.execute(
        """
        SELECT s.id, s.is_available
        FROM Seat s
        JOIN Examination_Hall h ON h.id = s.hall_id
        WHERE s.id = ? AND h.admin_id = ?
        """,
        (seat_id, admin_id),
    ).fetchone()
    if not row:
        conn.close()
        return {"success": False, "message": "Seat not found."}

    new_val = 0 if row["is_available"] == 1 else 1
    conn.execute("UPDATE Seat SET is_available = ? WHERE id = ?", (new_val, seat_id))
    conn.commit()
    conn.close()
    return {"success": True, "is_available": new_val}


# ==============================================================================
# EXAMINATIONS
# ==============================================================================

def get_examinations(admin_id):
    conn = get_db_connection()
    exams = conn.execute(
        """
        SELECT e.*,
               COUNT(DISTINCT ec.class_id) AS class_count,
               COUNT(DISTINCT sa.id) AS allocated_count
        FROM Examination e
        LEFT JOIN Examination_Class ec ON ec.examination_id = e.id
        LEFT JOIN Seating_Allocation sa ON sa.examination_id = e.id
        WHERE e.admin_id = ?
        GROUP BY e.id
        ORDER BY e.exam_date DESC, e.id DESC
        """,
        (admin_id,),
    ).fetchall()

    exam_list = []
    for ex in exams:
        ed = dict(ex)
        classes = conn.execute(
            """
            SELECT ec.class_id, c.class_name, ec.subject_id, s.subject_name, s.common_code
            FROM Examination_Class ec
            JOIN Class c ON c.id = ec.class_id
            JOIN Subject s ON s.id = ec.subject_id
            WHERE ec.examination_id = ?
            """,
            (ed["id"],),
        ).fetchall()
        ed["classes"] = [dict(c) for c in classes]
        exam_list.append(ed)

    conn.close()
    return exam_list


def create_examination(admin_id, exam_name, exam_date, session_time, class_subject_pairs):
    """
    Create an examination and link participating (class_id, subject_id) pairs.
    """
    if not exam_name.strip() or not exam_date.strip() or session_time not in ("Morning", "Afternoon"):
        return {"success": False, "message": "Exam name, date, and valid session (Morning/Afternoon) are required."}
    if not class_subject_pairs:
        return {"success": False, "message": "Select at least one participating class and its common subject."}

    conn = get_db_connection()
    cur = conn.execute(
        "INSERT INTO Examination (admin_id, exam_name, exam_date, session) VALUES (?, ?, ?, ?)",
        (admin_id, exam_name.strip(), exam_date.strip(), session_time),
    )
    exam_id = cur.lastrowid

    for class_id, subject_id in class_subject_pairs:
        conn.execute(
            """
            INSERT OR IGNORE INTO Examination_Class (examination_id, class_id, subject_id)
            VALUES (?, ?, ?)
            """,
            (exam_id, int(class_id), int(subject_id)),
        )
        # Also associate students in that class with the subject if not already linked
        students = conn.execute(
            "SELECT id FROM Student WHERE admin_id = ? AND class_id = ?",
            (admin_id, int(class_id)),
        ).fetchall()
        for stu in students:
            conn.execute(
                "INSERT OR IGNORE INTO Student_Subject (student_id, subject_id) VALUES (?, ?)",
                (stu["id"], int(subject_id)),
            )

    conn.commit()
    conn.close()
    return {"success": True, "id": exam_id, "message": f"Examination '{exam_name}' created."}


def delete_examination(admin_id, exam_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM Examination WHERE id = ? AND admin_id = ?", (exam_id, admin_id))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Examination deleted."}


def get_exam_participants(admin_id, exam_id):
    """
    Return all students registered for a given examination along with their common subject.
    """
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT st.id AS student_id, st.usn, st.name, st.branch, st.semester, st.section,
               sub.id AS subject_id, sub.subject_name, sub.common_code,
               COALESCE(sm.subject_code, sub.common_code) AS branch_subject_code
        FROM Examination_Class ec
        JOIN Student st ON st.class_id = ec.class_id AND st.admin_id = ?
        JOIN Subject sub ON sub.id = ec.subject_id
        LEFT JOIN Subject_Mapping sm ON sm.subject_id = sub.id AND UPPER(sm.branch) = UPPER(st.branch) AND sm.admin_id = ?
        WHERE ec.examination_id = ?
        ORDER BY st.branch, st.semester, st.section, st.usn
        """,
        (admin_id, admin_id, exam_id),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ==============================================================================
# GRAPH COLORING + BACKTRACKING ALLOCATION & REALLOCATION
# ==============================================================================

def allocate_examination_seats(admin_id, exam_id, hall_id,
                               check_diagonal=False, replace_existing=False):
    """
    Allocate examination students only in the selected examination hall.
    """

    conn = get_db_connection()

    try:
        # 1. Verify examination
        exam = conn.execute(
            "SELECT * FROM Examination WHERE id = ? AND admin_id = ?",
            (exam_id, admin_id),
        ).fetchone()

        if not exam:
            return {"success": False, "message": "Examination not found."}

        # 2. Verify selected hall belongs to this admin
        hall = conn.execute(
            """
            SELECT id FROM Examination_Hall
            WHERE id = ? AND admin_id = ?
            """,
            (hall_id, admin_id),
        ).fetchone()

        if not hall:
            return {"success": False, "message": "Selected hall not found."}

        # 3. Check existing allocation
        existing_count = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM Seating_Allocation
            WHERE examination_id = ? AND admin_id = ?
            """,
            (exam_id, admin_id),
        ).fetchone()["cnt"]

        if existing_count > 0 and not replace_existing:
            return {
                "success": False,
                "needs_confirmation": True,
                "message": "An allocation already exists for this examination. Confirm to replace it.",
            }

        # 4. Fetch seats ONLY from selected hall
        seats = conn.execute(
            """
            SELECT s.*, h.hall_name, h.hall_number
            FROM Seat s
            JOIN Examination_Hall h ON h.id = s.hall_id
            WHERE h.admin_id = ? AND h.id = ?
            ORDER BY s.row_num, s.col_num
            """,
            (admin_id, hall_id),
        ).fetchall()

    finally:
        conn.close()

    # 5. Get students registered for this examination
    students = get_exam_participants(admin_id, exam_id)

    if not students:
        return {
            "success": False,
            "message": "No students are registered in the classes selected for this examination.",
        }

    if len(students) > len(seats):
        return {
            "success": False,
            "message": (
                f"Not enough seats in the selected hall. "
                f"{len(students)} students need seats, but only {len(seats)} seats are available."
            ),
        }

    # 6. Run Graph Coloring + Backtracking
    graph = build_seat_graph(seats, check_diagonal=check_diagonal)

    result = solve_seating_backtracking(
        students, graph["vertices"], graph["adj"]
    )

    if not result["success"]:
        return {
            "success": False,
            "message": result["message"],
            "stats": result["stats"],
        }

    # 7. Prepare allocation records
    alloc_records = []

    for seat_id, stu in result["assignment"].items():
        seat_info = graph["seat_map"][seat_id]

        alloc_records.append({
            "seat_id": seat_id,
            "hall_id": hall_id,
            "student_id": stu["student_id"],
            "subject_id": stu["subject_id"],
            "usn": stu["usn"],
        })

    expected_ids = {s["student_id"] for s in students}

    validation = validate_seating_arrangement(
        alloc_records,
        expected_ids,
        graph["vertices"],
        graph["adj"],
    )

    if not validation["is_valid"]:
        return {
            "success": False,
            "message": "Validation failed: " + "; ".join(validation["errors"]),
        }

    # 8. Save allocation
    conn = get_db_connection()

    try:
        conn.execute("BEGIN")

        conn.execute(
            """
            DELETE FROM Seating_Allocation
            WHERE examination_id = ? AND admin_id = ?
            """,
            (exam_id, admin_id),
        )

        for rec in alloc_records:
            conn.execute(
                """
                INSERT INTO Seating_Allocation
                    (admin_id, examination_id, student_id,
                     hall_id, seat_id, subject_id, is_valid)
                VALUES (?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    admin_id,
                    exam_id,
                    rec["student_id"],
                    rec["hall_id"],
                    rec["seat_id"],
                    rec["subject_id"],
                ),
            )

        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

    return {
        "success": True,
        "message": result["message"],
        "allocated_count": len(alloc_records),
        "stats": result["stats"],
    }



def get_seating_layout(admin_id, exam_id, check_diagonal=False):
    """
    Return hall-by-hall seat grid with allocation details and live validation status.
    """
    conn = get_db_connection()
    exam = conn.execute(
        "SELECT * FROM Examination WHERE id = ? AND admin_id = ?",
        (exam_id, admin_id),
    ).fetchone()
    if not exam:
        conn.close()
        return None

    halls = conn.execute(
        "SELECT * FROM Examination_Hall WHERE admin_id = ? ORDER BY hall_number",
        (admin_id,),
    ).fetchall()

    seats = conn.execute(
        """
        SELECT s.*, h.hall_number, h.hall_name
        FROM Seat s
        JOIN Examination_Hall h ON h.id = s.hall_id
        WHERE h.admin_id = ?
        ORDER BY h.hall_number, s.row_num, s.col_num
        """,
        (admin_id,),
    ).fetchall()

    allocs = conn.execute(
        """
        SELECT sa.*, st.usn, st.name AS student_name, st.branch, st.semester, st.section,
               sub.subject_name, sub.common_code,
               COALESCE(sm.subject_code, sub.common_code) AS branch_subject_code
        FROM Seating_Allocation sa
        JOIN Student st ON st.id = sa.student_id
        JOIN Subject sub ON sub.id = sa.subject_id
        LEFT JOIN Subject_Mapping sm
            ON sm.subject_id = sub.id
            AND TRIM(UPPER(sm.branch)) = TRIM(UPPER(st.branch))
            AND sm.admin_id = ?
        WHERE sa.examination_id = ? AND sa.admin_id = ?
        """,
        (admin_id, exam_id, admin_id),
    ).fetchall()

    alloc_dicts = [dict(a) for a in allocs]
    graph = build_seat_graph(seats, check_diagonal=check_diagonal)
    participants = get_exam_participants(admin_id, exam_id)
    validation = validate_seating_arrangement(
        alloc_dicts,
        {p["student_id"] for p in participants},
        graph["vertices"],
        graph["adj"],
    )

    alloc_by_seat = {a["seat_id"]: a for a in alloc_dicts}
    seats_by_hall = {}
    for s in seats:
        sd = dict(s)
        alloc = alloc_by_seat.get(sd["id"])
        sd["allocation"] = alloc
        if sd["is_available"] == 0:
            sd["visual_state"] = "unavailable"
        elif alloc:
            if sd["id"] in validation["invalid_seat_ids"]:
                sd["visual_state"] = "invalid"
            else:
                sd["visual_state"] = "allocated"
        else:
            sd["visual_state"] = "available"
        seats_by_hall.setdefault(sd["hall_id"], []).append(sd)

    hall_layouts = []
    for h in halls:
        hd = dict(h)
        h_seats = seats_by_hall.get(hd["id"], [])
        hd["seats"] = h_seats
        hd["occupied_count"] = sum(1 for s in h_seats if s["allocation"] is not None)
        hd["available_count"] = sum(1 for s in h_seats if s["is_available"] == 1)
        hall_layouts.append(hd)

    return {
        "examination": dict(exam),
        "halls": hall_layouts,
        "validation": {
            "is_valid": validation["is_valid"],
            "errors": validation["errors"],
        },
        "total_participants": len(participants),
        "total_allocated": len(alloc_dicts),
    }


def get_dashboard_and_utilization(admin_id, exam_id=None):
    """Return real database statistics and hall-wise utilization."""
    conn = get_db_connection()

    total_students = conn.execute("SELECT COUNT(*) FROM Student WHERE admin_id = ?", (admin_id,)).fetchone()[0]
    total_classes = conn.execute("SELECT COUNT(*) FROM Class WHERE admin_id = ?", (admin_id,)).fetchone()[0]
    total_halls = conn.execute("SELECT COUNT(*) FROM Examination_Hall WHERE admin_id = ?", (admin_id,)).fetchone()[0]
    total_exams = conn.execute("SELECT COUNT(*) FROM Examination WHERE admin_id = ?", (admin_id,)).fetchone()[0]

    total_available_seats = conn.execute(
        """
        SELECT COUNT(s.id)
        FROM Seat s
        JOIN Examination_Hall h ON h.id = s.hall_id
        WHERE h.admin_id = ? AND s.is_available = 1
        """,
        (admin_id,),
    ).fetchone()[0]

    # Pick specified exam or latest exam with allocations (or latest exam overall)
    target_exam = None
    if exam_id:
        target_exam = conn.execute(
            "SELECT * FROM Examination WHERE id = ? AND admin_id = ?",
            (exam_id, admin_id),
        ).fetchone()
    else:
        target_exam = conn.execute(
            """
            SELECT e.*
            FROM Examination e
            LEFT JOIN Seating_Allocation sa ON sa.examination_id = e.id
            WHERE e.admin_id = ?
            GROUP BY e.id
            ORDER BY COUNT(sa.id) DESC, e.exam_date DESC, e.id DESC
            LIMIT 1
            """,
            (admin_id,),
        ).fetchone()

    occupied_seats = 0
    hall_util = []
    if target_exam:
        occupied_seats = conn.execute(
            "SELECT COUNT(*) FROM Seating_Allocation WHERE examination_id = ? AND admin_id = ?",
            (target_exam["id"], admin_id),
        ).fetchone()[0]

        rows = conn.execute(
            """
            SELECT h.id, h.hall_name, h.hall_number, h.total_capacity,
                   SUM(CASE WHEN s.is_available = 1 THEN 1 ELSE 0 END) AS available_capacity,
                   COUNT(sa.id) AS occupied_seats
            FROM Examination_Hall h
            LEFT JOIN Seat s ON s.hall_id = h.id
            LEFT JOIN Seating_Allocation sa ON sa.seat_id = s.id AND sa.examination_id = ?
            WHERE h.admin_id = ?
            GROUP BY h.id
            ORDER BY h.hall_number
            """,
            (target_exam["id"], admin_id),
        ).fetchall()
        for r in rows:
            d = dict(r)
            avail_cap = d["available_capacity"] or 0
            occ = d["occupied_seats"] or 0
            d["vacant_seats"] = max(0, avail_cap - occ)
            d["utilization_pct"] = round((occ / avail_cap) * 100, 1) if avail_cap > 0 else 0.0
            hall_util.append(d)
    else:
        rows = conn.execute(
            """
            SELECT h.id, h.hall_name, h.hall_number, h.total_capacity,
                   SUM(CASE WHEN s.is_available = 1 THEN 1 ELSE 0 END) AS available_capacity
            FROM Examination_Hall h
            LEFT JOIN Seat s ON s.hall_id = h.id
            WHERE h.admin_id = ?
            GROUP BY h.id
            ORDER BY h.hall_number
            """,
            (admin_id,),
        ).fetchall()
        for r in rows:
            d = dict(r)
            avail_cap = d["available_capacity"] or 0
            d["occupied_seats"] = 0
            d["vacant_seats"] = avail_cap
            d["utilization_pct"] = 0.0
            hall_util.append(d)

    conn.close()

    vacant_seats = max(0, total_available_seats - occupied_seats)
    util_pct = round((occupied_seats / total_available_seats) * 100, 1) if total_available_seats > 0 else 0.0

    return {
        "total_students": total_students,
        "total_classes": total_classes,
        "total_halls": total_halls,
        "total_exams": total_exams,
        "total_available_seats": total_available_seats,
        "occupied_seats": occupied_seats,
        "vacant_seats": vacant_seats,
        "utilization_pct": util_pct,
        "selected_exam": dict(target_exam) if target_exam else None,
        "hall_utilization": hall_util,
    }

