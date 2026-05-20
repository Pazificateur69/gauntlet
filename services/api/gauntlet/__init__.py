# Loading the Celery app here ensures `from celery import current_app` in
# request handlers sees an app configured with the broker URL from Django
# settings — without it, send_task() would use Celery's unconfigured default.
from .celery_app import app as celery_app

__all__ = ("celery_app",)
