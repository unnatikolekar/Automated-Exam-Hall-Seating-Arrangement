"""Validation checks for generated or existing seating arrangements."""


def validate_seating_arrangement(allocations, expected_student_ids, vertices, adj):
    """
    Validate a complete seating arrangement against all hard constraints:
    1. No duplicate student allocations
    2. No duplicate seat allocations
    3. All allocated seats exist and are available
    4. All expected students are allocated
    5. No two adjacent seats share the same common subject_id

    Args:
        allocations: list of dicts {seat_id, student_id, subject_id, usn, ...}
        expected_student_ids: set of student_ids that must be seated
        vertices: set or list of available seat_ids
        adj: adjacency dict {seat_id: set of neighbor seat_ids}

    Returns:
        dict {is_valid: bool, invalid_seat_ids: set, errors: list[str]}
    """
    vertex_set = set(vertices)
    seen_students = set()
    seen_seats = set()
    seat_to_alloc = {}
    invalid_seat_ids = set()
    errors = []

    for alloc in allocations:
        sid = alloc["seat_id"]
        stuid = alloc["student_id"]

        if sid not in vertex_set:
            invalid_seat_ids.add(sid)
            errors.append(f"Seat {sid} is unavailable or does not exist.")

        if sid in seen_seats:
            invalid_seat_ids.add(sid)
            errors.append(f"Duplicate allocation for seat {sid}.")
        seen_seats.add(sid)

        if stuid in seen_students:
            invalid_seat_ids.add(sid)
            errors.append(f"Duplicate allocation for student ID {stuid}.")
        seen_students.add(stuid)

        seat_to_alloc[sid] = alloc

    # Check common subject adjacency
    for sid, alloc in seat_to_alloc.items():
        for neighbor_id in adj.get(sid, ()):
            neighbor = seat_to_alloc.get(neighbor_id)
            if neighbor and neighbor["subject_id"] == alloc["subject_id"]:
                invalid_seat_ids.add(sid)
                invalid_seat_ids.add(neighbor_id)
                errors.append(
                    f"Adjacent seats {sid} and {neighbor_id} share common subject ID {alloc['subject_id']}."
                )

    missing_students = set(expected_student_ids) - seen_students
    if missing_students:
        errors.append(f"{len(missing_students)} student(s) were not allocated a seat.")

    return {
        "is_valid": len(errors) == 0 and len(invalid_seat_ids) == 0,
        "invalid_seat_ids": invalid_seat_ids,
        "errors": errors,
    }

