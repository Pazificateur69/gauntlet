"""Minimal Django settings used by the runner.

We don't run an HTTP layer here, but the runner reuses the api's ORM models
to write verdicts straight to Postgres. To do that we need Django configured.
This is intentionally a *thin* settings file — no middleware, no DRF, just
the DB and the `api_core` app.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# We copied api's `core/` directory into /app/api_core. Make it importable
# under both names so model paths line up between api and runner code.
sys.path.insert(0, str(BASE_DIR))

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "api_core.apps.CoreConfig",
]

# Override the app label so it matches what migrations created on the api
# side. We do this by importing the config and patching at startup.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "gauntlet"),
        "USER": os.environ.get("POSTGRES_USER", "gauntlet"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "gauntlet"),
        "HOST": os.environ.get("POSTGRES_HOST", "postgres"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 30,
    }
}

USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "runner-no-http-but-django-insists")

# --- Celery / Kafka shared config ---------------------------------------- #
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://redis:6379/1")
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_DEFAULT_QUEUE = "runner"

KAFKA_BOOTSTRAP_SERVERS = os.environ.get(
    "KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"
).split(",")
KAFKA_TOPIC_SUBMISSION_COMPLETED = "submission.completed"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "logging.Formatter",
            "format": '{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
        },
    },
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
