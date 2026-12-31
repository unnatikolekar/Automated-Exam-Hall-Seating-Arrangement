"""Student and Class management database service."""
import sqlite3
from database import get_db_connection


def get_classes(admin_id):
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT c.*, COUNT(s.id) AS student_count
        FROM Class c
        LEFT JOIN Student s ON s.class_id = c.id
        WHERE c.admin_id = ?
        GROUP BY c.id
        ORDER BY c.branch, c.semester, c.section
        """,
        (admin_id,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_or_create_class(conn, admin_id, branch, semester, section):
    branch_u = branch.strip().upper()
    sem_s = str(semester).strip()
    sec_u = section.strip().upper()
    class_name = f"{branch_u} - Sem {sem_s} - Sec {sec_u}"

    row = conn.execute(
        "SELECT id FROM Class WHERE admin_id = ? AND branch = ? AND semester = ? AND section = ?",
        (admin_id, branch_u, sem_s, sec_u),
    ).fetchone()
    if row:
        return row["id"]

    cur = conn.execute(
        "INSERT INTO Class (admin_id, branch, semester, section, class_name) VALUES (?, ?, ?, ?, ?)",
        (admin_id, branch_u, sem_s, sec_u, class_name),
    )
    return cur.lastrowid


def create_class(admin_id, branch, semester, section, class_name=None):
    branch_u = branch.strip().upper()
    sem_s = str(semester).strip()
    sec_u = section.strip().upper()
    cname = (class_name or "").strip() or f"{branch_u} - Sem {sem_s} - Sec {sec_u}"

    conn = get_db_connection()
    try:
        cur = conn.execute(
            "INSERT INTO Class (admin_id, branch, semester, section, class_name) VALUES (?, ?, ?, ?, ?)",
            (admin_id, branch_u, sem_s, sec_u, cname),
        )
        conn.commit()
        cid = cur.lastrowid
        conn.close()
        return {"success": True, "id": cid, "message": f"Class '{cname}' created."}
    except sqlite3.IntegrityError:
        conn.close()
        return {"success": False, "message": "This Branch, Semester, and Section combination already exists."}


def delete_class(admin_id, class_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM Class WHERE id = ? AND admin_id = ?", (class_id, admin_id))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Class deleted."}


def get_existing_usns(admin_id):
    conn = get_db_connection()
    rows = conn.execute("SELECT usn FROM Student WHERE admin_id = ?", (admin_id,)).fetchall()
    conn.close()
    return {r["usn"].upper() for r in rows}


def get_students(admin_id, search="", branch="", semester="", section=""):
    conn = get_db_connection()
    query = """
        SELECT s.*,
               GROUP_CONCAT(sub.subject_name, ', ') AS subjects
        FROM Student s
        LEFT JOIN Student_Subject ss ON ss.student_id = s.id
        LEFT JOIN Subject sub ON sub.id = ss.subject_id
        WHERE s.admin_id = ?
    """
    params = [admin_id]

    if search:
        like = f"%{search.strip()}%"
        query += " AND (UPPER(s.usn) LIKE UPPER(?) OR LOWER(s.name) LIKE LOWER(?))"
        params.extend([like, like])
    if branch:
        query += " AND UPPER(s.branch) = UPPER(?)"
        params.append(branch.strip())
    if semester:
        query += " AND s.semester = ?"
        params.append(str(semester).strip())
    if section:
        query += " AND UPPER(s.section) = UPPER(?)"
        params.append(section.strip())

    query += " GROUP BY s.id ORDER BY s.branch, s.semester, s.section, s.usn"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_student(admin_id, usn, name, branch, semester, section, subject_ids=None):
    usn_u = usn.strip().upper()
    name_s = name.strip()
    branch_u = branch.strip().upper()
    sem_s = str(semester).strip()
    sec_u = section.strip().upper()

    if not usn_u or not name_s or not branch_u or not sem_s or not sec_u:
        return {"success": False, "message": "All student fields (USN, Name, Branch, Semester, Section) are required."}

    conn = get_db_connection()
    try:
        class_id = get_or_create_class(conn, admin_id, branch_u, sem_s, sec_u)
        cur = conn.execute(
            """
            INSERT INTO Student (admin_id, usn, name, class_id, branch, semester, section)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (admin_id, usn_u, name_s, class_id, branch_u, sem_s, sec_u),
        )
        student_id = cur.lastrowid

        if subject_ids:
            for sid in subject_ids:
                conn.execute(
                    "INSERT OR IGNORE INTO Student_Subject (student_id, subject_id) VALUES (?, ?)",
                    (student_id, int(sid)),
                )

        conn.commit()
        conn.close()
        return {"success": True, "id": student_id, "message": f"Student {usn_u} added successfully."}
    except sqlite3.IntegrityError:
        conn.close()
        return {"success": False, "message": f"Duplicate USN: '{usn_u}' already exists."}


def update_student(admin_id, student_id, usn, name, branch, semester, section, subject_ids=None):
    usn_u = usn.strip().upper()
    name_s = name.strip()
    branch_u = branch.strip().upper()
    sem_s = str(semester).strip()
    sec_u = section.strip().upper()

    conn = get_db_connection()
    try:
        class_id = get_or_create_class(conn, admin_id, branch_u, sem_s, sec_u)
        conn.execute(
            """
            UPDATE Student
            SET usn = ?, name = ?, class_id = ?, branch = ?, semester = ?, section = ?
            WHERE id = ? AND admin_id = ?
            """,
            (usn_u, name_s, class_id, branch_u, sem_s, sec_u, student_id, admin_id),
        )
        if subject_ids is not None:
            conn.execute("DELETE FROM Student_Subject WHERE student_id = ?", (student_id,))
            for sid in subject_ids:
                conn.execute(
                    "INSERT OR IGNORE INTO Student_Subject (student_id, subject_id) VALUES (?, ?)",
                    (student_id, int(sid)),
                )
        conn.commit()
        conn.close()
        return {"success": True, "message": f"Student {usn_u} updated."}
    except sqlite3.IntegrityError:
        conn.close()
        return {"success": False, "message": f"Duplicate USN: '{usn_u}' is already assigned to another student."}


def delete_student(admin_id, student_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM Student WHERE id = ? AND admin_id = ?", (student_id, admin_id))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Student deleted."}


def bulk_import_students(admin_id, records):
    """Insert validated student records from CSV/PDF preview into SQLite."""
    conn = get_db_connection()
    inserted = 0
    skipped = 0

    for rec in records:
        usn_u = str(rec.get("usn", "")).strip().upper()
        name_s = str(rec.get("name", "")).strip()
        branch_u = str(rec.get("branch", "")).strip().upper()
        sem_s = str(rec.get("semester", "")).strip()
        sec_u = str(rec.get("section", "")).strip().upper()

        if not usn_u or not name_s or not branch_u or not sem_s or not sec_u:
            skipped += 1
            continue

        try:
            class_id = get_or_create_class(conn, admin_id, branch_u, sem_s, sec_u)
            conn.execute(
                """
                INSERT INTO Student (admin_id, usn, name, class_id, branch, semester, section)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (admin_id, usn_u, name_s, class_id, branch_u, sem_s, sec_u),
            )
            inserted += 1
        except sqlite3.IntegrityError:
            skipped += 1

    conn.commit()
    conn.close()
    return {"inserted": inserted, "skipped": skipped}



def delete_all_students(admin_id):
    conn = get_db_connection()

    try:
        cursor = conn.execute(
            "DELETE FROM Student WHERE admin_id = ?",
            (admin_id,)
        )

        deleted_count = cursor.rowcount
        conn.commit()

        return {
            "success": True,
            "message": f"{deleted_count} student record(s) deleted successfully."
        }

    except sqlite3.Error as e:
        conn.rollback()
        return {
            "success": False,
            "message": f"Unable to delete students: {e}"
        }

    finally:
        conn.close()
