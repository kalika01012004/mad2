import os
from datetime import timedelta

SERVER_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STORAGE_DIR = os.path.join(SERVER_ROOT, "storage")
CSV_EXPORTS_DIR = os.path.join(STORAGE_DIR, "csv_exports")
PDF_REPORTS_DIR = os.path.join(STORAGE_DIR, "pdf_reports")
CLIENT_BUILD_DIR = os.path.abspath(os.path.join(SERVER_ROOT, "..", "client", "build"))

for _directory in (STORAGE_DIR, CSV_EXPORTS_DIR, PDF_REPORTS_DIR):
    os.makedirs(_directory, exist_ok=True)


class ServerSettings:
    APP_NAME = "Examination Management Portal - V2"
    APP_VERSION = "2.1.0"

    SECRET_KEY = os.environ.get("SECRET_KEY", "mad2-emp-v2-secret-key")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", f"sqlite:///{os.path.join(STORAGE_DIR, 'portal_data.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
    }

    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "mad2-emp-v2-jwt-signing-secret-key-2026")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=24)

    REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    CACHE_DEFAULT_TIMEOUT = int(os.environ.get("CACHE_DEFAULT_TIMEOUT", 120))
    CACHE_RETRY_COOLDOWN_SECONDS = int(os.environ.get("CACHE_RETRY_COOLDOWN_SECONDS", 30))

    CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1")
    CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")
    CELERY_TASK_ALWAYS_EAGER = os.environ.get("CELERY_TASK_ALWAYS_EAGER", "false").lower() == "true"

    SMTP_HOST = os.environ.get("SMTP_HOST", "localhost")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", 1025))
    SMTP_SENDER = os.environ.get("SMTP_SENDER", "noreply@emp.local")
    GCHAT_WEBHOOK_URL = os.environ.get("GCHAT_WEBHOOK_URL", "")

    EXPORTS_FOLDER = CSV_EXPORTS_DIR
    REPORTS_FOLDER = PDF_REPORTS_DIR
    STORAGE_FOLDER = STORAGE_DIR
    CLIENT_BUILD_FOLDER = CLIENT_BUILD_DIR
