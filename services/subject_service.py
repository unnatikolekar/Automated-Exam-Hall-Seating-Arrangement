"""Common Subject and Branch-Specific Subject Mapping service."""
import uuid
import sqlite3
from database import get_db_connection
def ensure_subject_mapping_semester():
    """Add semester support without recreating the existing table."""
    conn = get_db_connection()

    try:
        columns = [
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(Subject_Mapping)"
            ).fetchall()
        ]

        if "semester" not in columns:
            conn.execute(
                "ALTER TABLE Subject_Mapping ADD COLUMN semester TEXT"
            )
            conn.commit()
    finally:
        conn.close()
def get_subjects_for_class(admin_id, branch, semester):
    """Get only subjects mapped to a particular branch and semester."""
    ensure_subject_mapping_semester()

    conn = get_db_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                s.id,
                s.subject_name,
                s.common_code,
                m.subject_code,
                m.branch,
                m.semester
            FROM Subject_Mapping m
            JOIN Subject s ON s.id = m.subject_id
            WHERE m.admin_id = ?
              AND UPPER(m.branch) = UPPER(?)
              AND m.semester = ?
            ORDER BY s.subject_name
            """,
            (admin_id, branch.strip(), str(semester).strip()),
        ).fetchall()

        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_subjects(admin_id):
    ensure_subject_mapping_semester()
    conn = get_db_connection()
    subjects = conn.execute(
        "SELECT * FROM Subject WHERE admin_id = ? ORDER BY subject_name",
        (admin_id,),
    ).fetchall()

    mappings = conn.execute(
        """
        SELECT m.*, s.subject_name, s.common_code
        FROM Subject_Mapping m
        JOIN Subject s ON s.id = m.subject_id
        WHERE m.admin_id = ?
        ORDER BY s.subject_name, m.branch, m.subject_code
        """,
        (admin_id,),
    ).fetchall()
    conn.close()

    mapping_by_subject = {}
    for m in mappings:
        md = dict(m)
        mapping_by_subject.setdefault(md["subject_id"], []).append(md)

    result = []
    for s in subjects:
        sd = dict(s)
        sd["mappings"] = mapping_by_subject.get(sd["id"], [])
        result.append(sd)

    return result, [dict(m) for m in mappings]



def create_subject(admin_id, subject_name):
    name_s = subject_name.strip()

    if not name_s:
        return {
            "success": False,
            "message": "Subject name is required."
        }

    # Generate an internal code automatically
    code_u = f"AUTO-{admin_id}-{uuid.uuid4().hex[:10].upper()}"

    conn = get_db_connection()

    try:
        cur = conn.execute(
            """
            INSERT INTO Subject (admin_id, common_code, subject_name)
            VALUES (?, ?, ?)
            """,
            (admin_id, code_u, name_s),
        )

        conn.commit()

        return {
            "success": True,
            "id": cur.lastrowid,
            "message": f"Common subject '{name_s}' created."
        }

    except sqlite3.IntegrityError:
        conn.rollback()
        return {
            "success": False,
            "message": f"Common subject '{name_s}' already exists."
        }

    finally:
        conn.close()


def delete_subject(admin_id, subject_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM Subject WHERE id = ? AND admin_id = ?", (subject_id, admin_id))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Common subject deleted."}


def add_subject_mapping(
    admin_id, subject_id, branch, semester, subject_code
):
    branch_u = branch.strip().upper()
    semester_s = str(semester).strip()
    code_u = subject_code.strip().upper()

    if not subject_id or not branch_u or not semester_s or not code_u:
        return {
            "success": False,
            "message": "Subject, Branch, Semester and Subject Code are required."
        }

    ensure_subject_mapping_semester()

    conn = get_db_connection()

    try:
        subject = conn.execute(
            "SELECT id FROM Subject WHERE id = ? AND admin_id = ?",
            (int(subject_id), admin_id)
        ).fetchone()

        if not subject:
            return {
                "success": False,
                "message": "Please select a valid subject."
            }

        existing = conn.execute(
            """
            SELECT id, semester
            FROM Subject_Mapping
            WHERE admin_id = ?
              AND branch = ?
              AND subject_code = ?
            """,
            (admin_id, branch_u, code_u)
        ).fetchone()

        if existing:
            if not existing["semester"]:
                conn.execute(
                    """
                    UPDATE Subject_Mapping
                    SET semester = ?, subject_id = ?
                    WHERE id = ? AND admin_id = ?
                    """,
                    (semester_s, int(subject_id), existing["id"], admin_id)
                )
                conn.commit()

                return {
                    "success": True,
                    "message": "Existing mapping updated with semester."
                }

            return {
                "success": False,
                "message": "This branch subject code is already mapped."
            }

        conn.execute(
            """
            INSERT INTO Subject_Mapping
            (admin_id, subject_id, branch, subject_code, semester)
            VALUES (?, ?, ?, ?, ?)
            """,
            (admin_id, int(subject_id), branch_u, code_u, semester_s)
        )

        conn.commit()

        return {
            "success": True,
            "message": f"{branch_u} subject mapping added successfully."
        }

    except sqlite3.IntegrityError:
        conn.rollback()
        return {
            "success": False,
            "message": "This subject mapping already exists."
        }

    finally:
        conn.close()


def delete_subject_mapping(admin_id, mapping_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM Subject_Mapping WHERE id = ? AND admin_id = ?", (mapping_id, admin_id))
    conn.commit()
    conn.close()
    return {"success": True, "message": "Subject mapping removed."}


def assign_subject_to_class_students(admin_id, class_id, subject_id):
    """Associate all students in a class with a common subject."""
    conn = get_db_connection()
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
    return {"success": True, "count": len(students)} 