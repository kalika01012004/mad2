"""Celery worker instance and periodic beat schedule configuration."""

import os
import sys
from celery import Celery
from celery.schedules import crontab

_SERVER_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SERVER_ROOT not in sys.path:
    sys.path.insert(0, _SERVER_ROOT)

from core.settings import ServerSettings  # noqa: E402

celery_instance = Celery(
    "emp_portal_workers",
    broker=ServerSettings.CELERY_BROKER_URL,
    backend=ServerSettings.CELERY_RESULT_BACKEND,
    include=["workers.jobs"],
)

celery_instance.conf.update(
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_always_eager=ServerSettings.CELERY_TASK_ALWAYS_EAGER,
    beat_schedule={
        "daily-examination-reminder-job": {
            "task": "workers.jobs.dispatch_daily_reminders",
            "schedule": crontab(hour=8, minute=0),
        },
        "monthly-examination-report-job": {
            "task": "workers.jobs.compile_monthly_report",
            "schedule": crontab(day_of_month=1, hour=9, minute=0),
        },
    },
)
