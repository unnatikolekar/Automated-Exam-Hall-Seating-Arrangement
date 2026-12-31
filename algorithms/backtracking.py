"""Backtracking solver for Graph-Coloring-based Exam Hall Seating Arrangement."""
from collections import defaultdict
from algorithms.graph_coloring import is_color_safe


def solve_seating_backtracking(students, vertices, adj, max_backtracks=50000):
    """
    Allocate students to seat vertices using Graph Coloring + Backtracking.

    Each student's common `subject_id` acts as the vertex color.
    No two adjacent seats (edge in `adj`) may receive the same `subject_id`.

    Args:
        students: list of dicts with at least {student_id, usn, name, branch, semester, section, subject_id, subject_name}
        vertices: ordered list of available seat IDs
        adj: adjacency dict {seat_id: set of neighbor seat_ids}
        max_backtracks: safety bound to prevent exponential hang on infeasible instances

    Returns:
        dict with {success, assignment, message, stats}
        where assignment maps seat_id -> student dict
    """
    total_students = len(students)
    total_seats = len(vertices)

    if total_students == 0:
        return {
            "success": False,
            "assignment": {},
            "message": "No registered students found for this examination.",
            "stats": {"backtracks": 0, "checks": 0},
        }

    if total_students > total_seats:
        return {
            "success": False,
            "assignment": {},
            "message": (
                f"Insufficient seating capacity: {total_students} students require seats, "
                f"but only {total_seats} available seats exist across the examination halls."
            ),
            "stats": {"backtracks": 0, "checks": 0},
        }

    # Group students by common subject_id (color)
    # Using deterministic ordering within each group by USN
    color_groups = defaultdict(list)
    for stu in sorted(students, key=lambda x: x["usn"]):
        color_groups[stu["subject_id"]].append(stu)

    # Active target seats: first `total_students` seats, or all vertices if we need spacing
    # Note: If total_students < total_seats, leaving gaps can help satisfy coloring!
    # So we allow skipping a seat (leaving it empty) ONLY when total_seats > total_students.
    empty_budget = total_seats - total_students

    assignment = {}
    stats = {"backtracks": 0, "checks": 0}
    aborted = False

    def remaining_student_count():
        return sum(len(g) for g in color_groups.values())

    def ordered_colors():
        # Heuristic: Most-populous remaining subject first (prevents bottlenecking at the end)
        active = [cid for cid, grp in color_groups.items() if grp]
        active.sort(key=lambda cid: (-len(color_groups[cid]), cid))
        return active

    def backtrack(seat_idx, remaining_empty):
        nonlocal aborted
        if remaining_student_count() == 0:
            return True

        if seat_idx >= total_seats or aborted:
            return False

        seat_id = vertices[seat_idx]
        candidate_colors = ordered_colors()

        for cid in candidate_colors:
            stats["checks"] += 1
            if is_color_safe(seat_id, cid, assignment, adj):
                student = color_groups[cid].pop(0)
                assignment[seat_id] = student

                if backtrack(seat_idx + 1, remaining_empty):
                    return True

                # Backtrack
                assignment.pop(seat_id, None)
                color_groups[cid].insert(0, student)
                stats["backtracks"] += 1
                if stats["backtracks"] >= max_backtracks:
                    aborted = True
                    return False

        # If we have spare empty seats, we can leave this seat vacant to break adjacency
        if remaining_empty > 0:
            if backtrack(seat_idx + 1, remaining_empty - 1):
                return True

        return False

    solved = backtrack(0, empty_budget)

    if not solved:
        reason = (
            "Seating constraints could not be satisfied: too many students are writing "
            "the same common subject to be seated without adjacent conflicts in the available halls."
        )
        if aborted:
            reason += " (Search limit reached while backtracking.)"
        return {
            "success": False,
            "assignment": {},
            "message": reason,
            "stats": stats,
        }

    return {
        "success": True,
        "assignment": assignment,
        "message": f"Successfully allocated {total_students} students with zero subject-adjacency conflicts.",
        "stats": stats,
    }

