"""Graph representation and Graph Coloring constraint helpers for Exam Hall Seating."""


def build_seat_graph(seats, check_diagonal=False):
    """
    Represent every available seat as a vertex in an undirected graph G = (V, E).

    Args:
        seats: Iterable of dicts/rows with keys: id, hall_id, row_num, col_num, seat_label, is_available
        check_diagonal: Whether to add edges between diagonally adjacent seats.

    Returns:
        dict with:
            - vertices: ordered list of available seat IDs
            - adj: dict mapping seat_id -> set of adjacent seat_ids
            - seat_map: dict mapping seat_id -> seat dict
    """
    seat_map = {}
    coord_lookup = {}  # (hall_id, row_num, col_num) -> seat_id
    vertices = []

    sorted_seats = sorted(
        seats,
        key=lambda s: (s["hall_id"], s["row_num"], s["col_num"])
    )

    for s in sorted_seats:
        if int(s["is_available"]) != 1:
            continue
        sid = s["id"]
        seat_dict = dict(s)
        seat_map[sid] = seat_dict
        coord_lookup[(s["hall_id"], s["row_num"], s["col_num"])] = sid
        vertices.append(sid)

    adj = {sid: set() for sid in vertices}

    orthogonal_offsets = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    diagonal_offsets = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
    offsets = orthogonal_offsets + (diagonal_offsets if check_diagonal else [])

    for sid in vertices:
        s = seat_map[sid]
        hid, r, c = s["hall_id"], s["row_num"], s["col_num"]
        for dr, dc in offsets:
            neighbor_id = coord_lookup.get((hid, r + dr, c + dc))
            if neighbor_id is not None and neighbor_id != sid:
                adj[sid].add(neighbor_id)
                adj[neighbor_id].add(sid)

    return {
        "vertices": vertices,
        "adj": adj,
        "seat_map": seat_map,
    }


def is_color_safe(seat_id, common_subject_id, assignment, adj):
    """
    Graph Coloring check:
    Ensure no adjacent seat in the graph has been assigned the same common_subject_id (color).
    """
    for neighbor_id in adj.get(seat_id, ()):
        neighbor_student = assignment.get(neighbor_id)
        if neighbor_student is not None:
            if neighbor_student["subject_id"] == common_subject_id:
                return False
    return True

