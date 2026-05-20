"""Celery entrypoint for the runner. Tasks are defined in `runner.tasks`."""
from __future__ import annotations

import os

import django
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "runner.django_settings")
django.setup()

app = Celery("gauntlet-runner")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks(["runner"])

# Make the runner's task discoverable under the same name the api uses.
import runner.tasks  # noqa: E402,F401
