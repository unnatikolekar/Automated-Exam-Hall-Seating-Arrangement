# Automated Exam Hall Seating Arrangement System

A full-stack college examination management web application built with **Python (Flask)**, **SQLite**, **HTML**, **CSS**, and **JavaScript**, using **Graph Coloring** and **Backtracking** algorithms for conflict-free seating allocation.

## Folder Structure

```
ExamHall/
├── app.py                  # Main Flask application and routes
├── config.py               # Application configuration
├── database.py             # SQLite connection and relational schema
├── requirements.txt        # Python dependencies
├── algorithms/
│   ├── graph_coloring.py   # Seat graph G=(V,E) and color-safety checks
│   ├── backtracking.py     # Backtracking search solver
│   └── seat_validation.py  # Arrangement constraint validator
├── services/
│   ├── student_service.py  # Class and student CRUD + bulk import
│   ├── subject_service.py  # Common subjects and branch code mappings
│   ├── allocation_service.py # Examinations, halls, seating, utilization
│   └── report_service.py   # PDF (ReportLab) and CSV (Pandas) report generator
├── imports/
│   ├── csv_import.py       # Pandas CSV student parser & validator
│   └── pdf_import.py       # pdfplumber PDF student parser & validator
├── templates/              # Jinja2 HTML templates
├── static/
│   ├── css/style.css       # Blue-and-white UI stylesheet
│   ├── js/main.js          # Frontend UI helpers
│   └── images/
├── uploads/                # Uploaded CSV/PDF files
└── reports/                # Generated PDF/CSV reports
```

## Installation & Running Locally

1. Open a terminal inside the `ExamHall` folder:
   ```bash
   cd ExamHall
   ```
2. Install the required Python libraries:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the Flask server:
   ```bash
   python app.py
   ```
4. Open your browser and visit:
   `http://127.0.0.1:5000`

