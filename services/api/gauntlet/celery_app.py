"""Celery app for the api service.

The api process dispatches tasks; the runner service consumes them. Both
share the same broker URL and the same task name so that
`current_app.send_task("runner.execute_submission", ...)` lands on the
runner's queue without the api needing to import runner code.
"""
from __future__ import annotations

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "gauntlet.settings")

app = Celery("gauntlet-api")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
