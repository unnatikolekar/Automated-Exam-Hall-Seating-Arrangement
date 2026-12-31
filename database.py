"""SQLite database connection and schema initialization."""
import sqlite3
from config import Config


def get_db_connection(db_path=None):
    """Return a SQLite connection with foreign keys enabled and Row factory."""
    path = db_path or Config.DATABASE_PATH
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path=None):
    """Create all relational tables if they do not already exist."""
    conn = get_db_connection(db_path)
    cursor = conn.cursor()

    cursor.executescript(
        """
        CREATE TABLE IF NOT EXISTS Admin (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS Class (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            branch TEXT NOT NULL,
            semester TEXT NOT NULL,
            section TEXT NOT NULL,
            class_name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (admin_id) REFERENCES Admin(id) ON DELETE CASCADE,
            UNIQUE (admin_id, branch, semester, section)
        );

        CREATE TABLE IF NOT EXISTS Student (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            usn TEXT NOT NULL,
            name TEXT NOT NULL,
            class_id INTEGER,
            branch TEXT NOT NULL,
            semester TEXT NOT NULL,
            section TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (admin_id) REFERENCES Admin(id) ON DELETE CASCADE,
            FOREIGN KEY (class_id) REFERENCES Class(id) ON DELETE SET NULL,
            UNIQUE (admin_id, usn)
        );

        CREATE TABLE IF NOT EXISTS Subject (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            common_code TEXT NOT NULL,
            subject_name TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (admin_id) REFERENCES Admin(id) ON DELETE CASCADE,
            UNIQUE (admin_id, subject_name)
        );

        CREATE TABLE IF NOT EXISTS Subject_Mapping (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            branch TEXT NOT NULL,
            subject_code TEXT NOT NULL,
            FOREIGN KEY (admin_id) REFERENCES Admin(id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES Subject(id) ON DELETE CASCADE,
            UNIQUE (admin_id, branch, subject_code)
        );

        CREATE TABLE IF NOT EXISTS Student_Subject (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            FOREIGN KEY (student_id) REFERENCES Student(id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES Subject(id) ON DELETE CASCADE,
            UNIQUE (student_id, subject_id)
        );

        CREATE TABLE IF NOT EXISTS Examination (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            exam_name TEXT NOT NULL,
            exam_date TEXT NOT NULL,
            session TEXT NOT NULL CHECK (session IN ('Morning', 'Afternoon')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (admin_id) REFERENCES Admin(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS Examination_Class (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            examination_id INTEGER NOT NULL,
            class_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            FOREIGN KEY (examination_id) REFERENCES Examination(id) ON DELETE CASCADE,
            FOREIGN KEY (class_id) REFERENCES Class(id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES Subject(id) ON DELETE CASCADE,
            UNIQUE (examination_id, class_id, subject_id)
        );

        CREATE TABLE IF NOT EXISTS Examination_Hall (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            hall_name TEXT NOT NULL,
            hall_number TEXT NOT NULL,
            rows INTEGER NOT NULL CHECK (rows > 0),
            columns INTEGER NOT NULL CHECK (columns > 0),
            total_capacity INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (admin_id) REFERENCES Admin(id) ON DELETE CASCADE,
            UNIQUE (admin_id, hall_number)
        );

        CREATE TABLE IF NOT EXISTS Seat (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hall_id INTEGER NOT NULL,
            row_num INTEGER NOT NULL,
            col_num INTEGER NOT NULL,
            seat_label TEXT NOT NULL,
            is_available INTEGER NOT NULL DEFAULT 1 CHECK (is_available IN (0, 1)),
            FOREIGN KEY (hall_id) REFERENCES Examination_Hall(id) ON DELETE CASCADE,
            UNIQUE (hall_id, row_num, col_num)
        );

        CREATE TABLE IF NOT EXISTS Seating_Allocation (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            examination_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            hall_id INTEGER NOT NULL,
            seat_id INTEGER NOT NULL,
            subject_id INTEGER NOT NULL,
            is_valid INTEGER NOT NULL DEFAULT 1 CHECK (is_valid IN (0, 1)),
            allocated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (admin_id) REFERENCES Admin(id) ON DELETE CASCADE,
            FOREIGN KEY (examination_id) REFERENCES Examination(id) ON DELETE CASCADE,
            FOREIGN KEY (student_id) REFERENCES Student(id) ON DELETE CASCADE,
            FOREIGN KEY (hall_id) REFERENCES Examination_Hall(id) ON DELETE CASCADE,
            FOREIGN KEY (seat_id) REFERENCES Seat(id) ON DELETE CASCADE,
            FOREIGN KEY (subject_id) REFERENCES Subject(id) ON DELETE CASCADE,
            UNIQUE (examination_id, student_id),
            UNIQUE (examination_id, seat_id)
        );
        """
    )

    conn.commit()
    conn.close()

