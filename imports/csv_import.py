"""CSV student record parser using Pandas."""
import re
import pandas as pd


def _normalize_col(col_name):
    return re.sub(r"[^a-z0-9]", "", str(col_name).strip().lower())


def parse_csv_students(file_path, existing_usns=None):
    """
    Parse a CSV file of students using Pandas.

    Extracts: usn, name, branch, semester, section.
    Flags: duplicate USNs (in-file or already in DB), missing fields, invalid USN format.

    Returns:
        dict {records: list[dict], summary: dict, error: str|None}
    """
    existing_set = {u.strip().upper() for u in (existing_usns or set())}
    try:
        df = pd.read_csv(file_path, dtype=str, keep_default_na=False)
    except Exception as exc:
        return {
            "records": [],
            "summary": {"total": 0, "valid": 0, "duplicate": 0, "invalid": 0},
            "error": f"Unable to read CSV file: {exc}",
        }

    if df.empty:
        return {
            "records": [],
            "summary": {"total": 0, "valid": 0, "duplicate": 0, "invalid": 0},
            "error": "The uploaded CSV file is empty.",
        }

    # Map normalized column names
    col_map = {}
    for col in df.columns:
        norm = _normalize_col(col)
        if norm in {"usn", "rollno", "rollnumber", "studentusn", "id", "regno"}:
            col_map["usn"] = col
        elif norm in {"name", "studentname", "fullname"}:
            col_map["name"] = col
        elif norm in {"branch", "department", "dept", "program"}:
            col_map["branch"] = col
        elif norm in {"semester", "sem"}:
            col_map["semester"] = col
        elif norm in {"section", "sec", "division"}:
            col_map["section"] = col

    # Positional fallback if standard 5 columns without exact header names
    cols_list = list(df.columns)
    if "usn" not in col_map and len(cols_list) >= 1:
        col_map["usn"] = cols_list[0]
    if "name" not in col_map and len(cols_list) >= 2:
        col_map["name"] = cols_list[1]
    if "branch" not in col_map and len(cols_list) >= 3:
        col_map["branch"] = cols_list[2]
    if "semester" not in col_map and len(cols_list) >= 4:
        col_map["semester"] = cols_list[3]
    if "section" not in col_map and len(cols_list) >= 5:
        col_map["section"] = cols_list[4]

    seen_in_file = set()
    records = []
    valid_count = 0
    dup_count = 0
    invalid_count = 0

    for idx, row in df.iterrows():
        usn = str(row.get(col_map.get("usn", ""), "")).strip().upper()
        name = str(row.get(col_map.get("name", ""), "")).strip()
        branch = str(row.get(col_map.get("branch", ""), "")).strip().upper()
        semester = str(row.get(col_map.get("semester", ""), "")).strip()
        section = str(row.get(col_map.get("section", ""), "")).strip().upper()

        issues = []
        status = "valid"

        if not usn:
            issues.append("Missing USN")
        elif not re.match(r"^[A-Z0-9\-_]{3,25}$", usn):
            issues.append("Invalid USN format")

        if not name:
            issues.append("Missing Name")
        if not branch:
            issues.append("Missing Branch")
        if not semester:
            issues.append("Missing Semester")
        if not section:
            issues.append("Missing Section")

        if usn and (usn in existing_set or usn in seen_in_file):
            issues.append("Duplicate USN")
            status = "duplicate"

        if issues and status != "duplicate":
            status = "invalid"

        if status == "valid":
            valid_count += 1
            seen_in_file.add(usn)
        elif status == "duplicate":
            dup_count += 1
        else:
            invalid_count += 1

        records.append({
            "row_num": int(idx) + 1,
            "usn": usn,
            "name": name,
            "branch": branch,
            "semester": semester,
            "section": section,
            "status": status,
            "issues": ", ".join(issues),
        })

    return {
        "records": records,
        "summary": {
            "total": len(records),
            "valid": valid_count,
            "duplicate": dup_count,
            "invalid": invalid_count,
        },
        "error": None,
    }

