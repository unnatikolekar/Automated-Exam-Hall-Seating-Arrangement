"""End-to-end verification tests for ExamHall (Database, Algorithms, Services, CSV Import)."""
import os
import sys
import tempfile

# Ensure ExamHall is on sys.path
BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

from config import Config
from database import init_db, get_db_connection
from algorithms.graph_coloring import build_seat_graph
from algorithms.backtracking import solve_seating_backtracking
from algorithms.seat_validation import validate_seating_arrangement
from imports.csv_import import parse_csv_students
from services import student_service, subject_service, allocation_service


def run_tests():
    # Use a temporary SQLite DB so we don't pollute the user's production DB
    tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_db.close()
    Config.DATABASE_PATH = tmp_db.name

    try:
        init_db(tmp_db.name)
        print("1. Database schema initialized.")

        # Create Admin
        conn = get_db_connection()
        cur = conn.execute(
            "INSERT INTO Admin (full_name, email, password_hash) VALUES (?, ?, ?)",
            ("Test Admin", "admin@test.edu", "hashed_pw"),
        )
        admin_id = cur.lastrowid
        conn.commit()
        conn.close()

        # Test Common Subject + Branch Mappings
        s_math = subject_service.create_subject(admin_id, "MATH5", "Mathematics")
        s_algo = subject_service.create_subject(admin_id, "CS52", "Algorithms")
        assert s_math["success"] and s_algo["success"]

        assert subject_service.add_subject_mapping(admin_id, s_math["id"], "CSE", "22MAT51")["success"]
        assert subject_service.add_subject_mapping(admin_id, s_math["id"], "ECE", "22EC51")["success"]
        assert subject_service.add_subject_mapping(admin_id, s_math["id"], "EEE", "22EE51")["success"]
        print("2. Common subject & branch mappings verified.")

        # Test CSV Import with duplicates and invalid rows
        tmp_csv = tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, encoding="utf-8")
        tmp_csv.write(
            "USN,Name,Branch,Semester,Section\n"
            "2BU24CS001,Aarav,CSE,5,A\n"
            "2BU24CS002,Diya,CSE,5,A\n"
            "2BU24EC001,Kiran,ECE,5,A\n"
            "2BU24EC002,Meera,ECE,5,A\n"
            "2BU24EE001,Rohan,EEE,5,A\n"
            "2BU24CS001,Duplicate,CSE,5,A\n"
            ",MissingUSN,CSE,5,A\n"
        )
        tmp_csv.close()

        parsed = parse_csv_students(tmp_csv.name)
        os.unlink(tmp_csv.name)
        assert parsed["summary"]["valid"] == 5
        assert parsed["summary"]["duplicate"] == 1
        assert parsed["summary"]["invalid"] == 1
        valid_rows = [r for r in parsed["records"] if r["status"] == "valid"]
        imp = student_service.bulk_import_students(admin_id, valid_rows)
        assert imp["inserted"] == 5

        # Add manual student & test duplicate USN prevention
        assert student_service.add_student(admin_id, "2BU24CS003", "Vikram", "CSE", "5", "B")["success"]
        dup_res = student_service.add_student(admin_id, "2BU24CS003", "Vikram Dup", "CSE", "5", "B")
        assert not dup_res["success"], "Duplicate USN must be rejected"
        print("3. CSV import, manual entry, and duplicate USN prevention verified.")

        # Create Hall (3 rows x 4 cols = 12 seats) and mark 1 seat unavailable
        h_res = allocation_service.create_hall(admin_id, "Lecture Hall 1", "LH-101", 3, 4)
        assert h_res["success"]
        _, seats = allocation_service.get_hall_seats(admin_id, h_res["id"])
        assert len(seats) == 12
        allocation_service.toggle_seat_availability(admin_id, seats[0]["id"])

        # Create Exam: CSE (Sem 5 Sec A) & ECE (Sem 5 Sec A) writing Mathematics (same common subject!),
        # and EEE (Sem 5 Sec A) & CSE (Sem 5 Sec B) writing Algorithms
        classes = student_service.get_classes(admin_id)
        cmap = {(c["branch"], c["section"]): c["id"] for c in classes}
        pairs = [
            (cmap[("CSE", "A")], s_math["id"]),
            (cmap[("ECE", "A")], s_math["id"]),
            (cmap[("EEE", "A")], s_algo["id"]),
            (cmap[("CSE", "B")], s_algo["id"]),
        ]
        ex_res = allocation_service.create_examination(admin_id, "Midterm Exam", "2026-12-15", "Morning", pairs)
        assert ex_res["success"]

        # Allocate using Graph Coloring + Backtracking
        alloc_res = allocation_service.allocate_examination_seats(admin_id, ex_res["id"], check_diagonal=False)
        assert alloc_res["success"], f"Allocation failed: {alloc_res}"
        assert alloc_res["allocated_count"] == 6

        layout = allocation_service.get_seating_layout(admin_id, ex_res["id"])
        assert layout["validation"]["is_valid"], f"Validation errors: {layout['validation']['errors']}"
        print("4. Graph Coloring + Backtracking allocation & common-subject adjacency verified.")

        # Verify insufficient capacity detection
        h2_res = allocation_service.create_hall(admin_id, "Tiny Hall", "TH-1", 1, 2)
        allocation_service.delete_hall(admin_id, h_res["id"])
        fail_res = allocation_service.allocate_examination_seats(admin_id, ex_res["id"], replace_existing=True)
        assert not fail_res["success"] and "Insufficient seating capacity" in fail_res["message"]
        print("5. Insufficient capacity handling verified.")

        print("ALL BACKEND & ALGORITHM TESTS PASSED!")
    finally:
        if os.path.exists(tmp_db.name):
            os.unlink(tmp_db.name)


if __name__ == "__main__":
    run_tests()

