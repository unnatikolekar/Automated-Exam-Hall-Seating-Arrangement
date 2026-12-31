"""Text-based PDF student record parser using pdfplumber."""
import re
import pdfplumber


def _is_header_row(cells):
    joined = " ".join(str(c or "").lower() for c in cells)
    return any(k in joined for k in ("usn", "roll", "student name", "branch", "semester"))


def parse_pdf_students(file_path, existing_usns=None):
    """
    Extract student records from a text-based PDF using pdfplumber.

    Supports both PDF tables and structured text lines.
    Note: Scanned image-only PDFs are detected and reported (OCR is a future enhancement).

    Returns:
        dict {records: list[dict], summary: dict, error: str|None}
    """
    existing_set = {u.strip().upper() for u in (existing_usns or set())}
    raw_rows = []
    any_text_found = False

    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text() or ""
                if text.strip():
                    any_text_found = True

                tables = page.extract_tables() or []
                if tables:
                    for table in tables:
                        for row in table:
                            if not row:
                                continue
                            cleaned = [str(c or "").replace("\n", " ").strip() for c in row]
                            if not any(cleaned) or _is_header_row(cleaned):
                                continue
                            raw_rows.append(cleaned)
                elif text.strip():
                    # Line-based fallback when PDF has text without table borders
                    for line in text.splitlines():
                        line = line.strip()
                        if not line:
                            continue
                        if "," in line:
                            parts = [p.strip() for p in line.split(",")]
                        else:
                            parts = re.split(r"\s{2,}|\t|\|", line)
                            parts = [p.strip() for p in parts if p.strip()]
                        if len(parts) >= 3 and not _is_header_row(parts):
                            raw_rows.append(parts)
    except Exception as exc:
        return {
            "records": [],
            "summary": {"total": 0, "valid": 0, "duplicate": 0, "invalid": 0},
            "error": f"Unable to parse PDF file: {exc}",
        }

    if not any_text_found:
        return {
            "records": [],
            "summary": {"total": 0, "valid": 0, "duplicate": 0, "invalid": 0},
            "error": "No extractable text found in PDF. If this is a scanned image PDF, please use a text-based PDF or CSV (OCR is planned as a future enhancement).",
        }

    if not raw_rows:
        return {
            "records": [],
            "summary": {"total": 0, "valid": 0, "duplicate": 0, "invalid": 0},
            "error": "No student table rows could be extracted from the PDF.",
        }

    seen_in_file = set()
    records = []
    valid_count = 0
    dup_count = 0
    invalid_count = 0

    for idx, cols in enumerate(raw_rows, start=1):
        usn = (cols[0] if len(cols) > 0 else "").strip().upper()
        name = (cols[1] if len(cols) > 1 else "").strip()
        branch = (cols[2] if len(cols) > 2 else "").strip().upper()
        semester = (cols[3] if len(cols) > 3 else "").strip()
        section = (cols[4] if len(cols) > 4 else "").strip().upper()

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
            "row_num": idx,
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

