"""Report generation service for CSV and PDF downloads using Pandas and ReportLab."""
import os
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from config import Config
from database import get_db_connection
from services.allocation_service import get_dashboard_and_utilization


def _get_exam_allocation_rows(admin_id, exam_id):
    conn = get_db_connection()
    exam = conn.execute(
        "SELECT * FROM Examination WHERE id = ? AND admin_id = ?",
        (exam_id, admin_id),
    ).fetchone()
    rows = conn.execute(
        """
        SELECT h.hall_number, h.hall_name,
               s.row_num, s.col_num, s.seat_label,
               st.usn, st.name AS student_name, st.branch, st.semester, st.section,
               sub.subject_name, sub.common_code,
               COALESCE(sm.subject_code, sub.common_code) AS branch_subject_code
        FROM Seating_Allocation sa
        JOIN Examination_Hall h ON h.id = sa.hall_id
        JOIN Seat s ON s.id = sa.seat_id
        JOIN Student st ON st.id = sa.student_id
        JOIN Subject sub ON sub.id = sa.subject_id
        LEFT JOIN Subject_Mapping sm ON sm.subject_id = sub.id AND UPPER(sm.branch) = UPPER(st.branch) AND sm.admin_id = ?
        WHERE sa.examination_id = ? AND sa.admin_id = ?
        ORDER BY h.hall_number, s.row_num, s.col_num
        """,
        (admin_id, exam_id, admin_id),
    ).fetchall()
    conn.close()
    return (dict(exam) if exam else None), [dict(r) for r in rows]


def generate_csv_report(admin_id, report_type, exam_id=None):
    """Generate a CSV report in Config.REPORT_FOLDER and return its file path."""
    os.makedirs(Config.REPORT_FOLDER, exist_ok=True)
    filename = f"{report_type}_exam_{exam_id or 'all'}_admin_{admin_id}.csv"
    filepath = os.path.join(Config.REPORT_FOLDER, filename)

    if report_type == "utilization":
        stats = get_dashboard_and_utilization(admin_id, exam_id)
        df = pd.DataFrame(stats["hall_utilization"])
        if df.empty:
            df = pd.DataFrame(columns=["hall_number", "hall_name", "total_capacity", "available_capacity", "occupied_seats", "vacant_seats", "utilization_pct"])
        df.to_csv(filepath, index=False)
        return filepath

    exam, rows = _get_exam_allocation_rows(admin_id, exam_id)
    if report_type == "student_wise":
        rows = sorted(rows, key=lambda r: r["usn"])
    elif report_type == "hall_wise":
        rows = sorted(rows, key=lambda r: (r["hall_number"], r["row_num"], r["col_num"]))

    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(columns=[
            "hall_number", "hall_name", "row_num", "col_num", "seat_label",
            "usn", "student_name", "branch", "semester", "section",
            "subject_name", "branch_subject_code"
        ])
    df.to_csv(filepath, index=False)
    return filepath


def generate_pdf_report(admin_id, report_type, exam_id=None):
    """Generate a formatted PDF report using ReportLab and return its file path."""
    os.makedirs(Config.REPORT_FOLDER, exist_ok=True)
    filename = f"{report_type}_exam_{exam_id or 'all'}_admin_{admin_id}.pdf"
    filepath = os.path.join(Config.REPORT_FOLDER, filename)

    styles = getSampleStyleSheet()
    elements = []

    if report_type == "utilization":
        stats = get_dashboard_and_utilization(admin_id, exam_id)
        doc = SimpleDocTemplate(filepath, pagesize=A4)
        elements.append(Paragraph("Hall Utilization Report", styles["Title"]))
        if stats["selected_exam"]:
            ex = stats["selected_exam"]
            elements.append(Paragraph(f"Examination: {ex['exam_name']} ({ex['exam_date']} - {ex['session']})", styles["Normal"]))
        elements.append(Spacer(1, 14))

        table_data = [["Hall No", "Hall Name", "Total Cap.", "Available", "Occupied", "Vacant", "Utilization %"]]
        for h in stats["hall_utilization"]:
            table_data.append([
                h["hall_number"],
                h["hall_name"],
                str(h["total_capacity"]),
                str(h["available_capacity"] or 0),
                str(h["occupied_seats"]),
                str(h["vacant_seats"]),
                f"{h['utilization_pct']}%",
            ])

        t = Table(table_data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d4ed8")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ALIGN", (2, 1), (-1, -1), "CENTER"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
        ]))
        elements.append(t)
        doc.build(elements)
        return filepath

    exam, rows = _get_exam_allocation_rows(admin_id, exam_id)
    exam_title = f"{exam['exam_name']} | {exam['exam_date']} ({exam['session']})" if exam else "Examination Report"

    if report_type == "seat_slips":
        doc = SimpleDocTemplate(filepath, pagesize=A4)
        elements.append(Paragraph("Individual Student Seat Allotment Slips", styles["Title"]))
        elements.append(Paragraph(exam_title, styles["Heading3"]))
        elements.append(Spacer(1, 12))

        if not rows:
            elements.append(Paragraph("No seat allocations found for this examination.", styles["Normal"]))
        else:
            for idx, r in enumerate(sorted(rows, key=lambda x: x["usn"])):
                slip_data = [
                    ["EXAMINATION SEAT ALLOTMENT SLIP", ""],
                    ["Student Name", r["student_name"]],
                    ["USN", r["usn"]],
                    ["Branch / Sem / Sec", f"{r['branch']} | Sem {r['semester']} | Sec {r['section']}"],
                    ["Examination", exam["exam_name"] if exam else ""],
                    ["Date & Session", f"{exam['exam_date']} ({exam['session']})" if exam else ""],
                    ["Subject", f"{r['subject_name']} ({r['branch_subject_code']})"],
                    ["Hall Number", f"{r['hall_number']} ({r['hall_name']})"],
                    ["Row / Seat Number", f"Row {r['row_num']} | Seat {r['seat_label']}"],
                ]
                slip_table = Table(slip_data, colWidths=[170, 310])
                slip_table.setStyle(TableStyle([
                    ("SPAN", (0, 0), (1, 0)),
                    ("BACKGROUND", (0, 0), (1, 0), colors.HexColor("#1d4ed8")),
                    ("TEXTCOLOR", (0, 0), (1, 0), colors.white),
                    ("FONTNAME", (0, 0), (1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                    ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#eff6ff")),
                    ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#94a3b8")),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]))
                elements.append(slip_table)
                elements.append(Spacer(1, 14))
                if (idx + 1) % 3 == 0 and idx + 1 < len(rows):
                    elements.append(PageBreak())

        doc.build(elements)
        return filepath

    # Hall-wise, Student-wise, or Exam-wise tabular PDF
    doc = SimpleDocTemplate(filepath, pagesize=landscape(A4))
    title_map = {
        "hall_wise": "Hall-Wise Seating Arrangement Report",
        "student_wise": "Student-Wise Seating Allocation Report",
        "exam_wise": "Examination-Wise Allocation Report",
    }
    elements.append(Paragraph(title_map.get(report_type, "Seating Allocation Report"), styles["Title"]))
    elements.append(Paragraph(exam_title, styles["Heading3"]))
    elements.append(Spacer(1, 12))

    if report_type == "student_wise":
        rows = sorted(rows, key=lambda r: r["usn"])

    table_data = [["Hall", "Row", "Seat", "USN", "Student Name", "Branch", "Sem/Sec", "Subject (Code)"]]
    for r in rows:
        table_data.append([
            f"{r['hall_number']}",
            str(r["row_num"]),
            r["seat_label"],
            r["usn"],
            r["student_name"],
            r["branch"],
            f"S{r['semester']}-{r['section']}",
            f"{r['subject_name']} ({r['branch_subject_code']})",
        ])

    if len(table_data) == 1:
        elements.append(Paragraph("No allocations found for this examination.", styles["Normal"]))
    else:
        t = Table(table_data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d4ed8")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ]))
        elements.append(t)

    doc.build(elements)
    return filepath

