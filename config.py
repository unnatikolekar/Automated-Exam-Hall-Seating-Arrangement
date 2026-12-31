"""Application configuration for the Automated Exam Hall Seating Arrangement System."""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "exam-hall-seating-secret-key-change-in-prod")
    DATABASE_PATH = os.path.join(BASE_DIR, "exam_hall.db")
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
    REPORT_FOLDER = os.path.join(BASE_DIR, "reports")
    ALLOWED_EXTENSIONS = {"csv", "pdf"}
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max upload

