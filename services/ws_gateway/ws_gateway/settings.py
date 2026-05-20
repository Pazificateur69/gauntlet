"""Django Channels gateway. No DB, no auth surface to the world — just an
ASGI WebSocket endpoint backed by a Redis channel layer."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "ws-gw-dev")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "channels",
]

MIDDLEWARE: list[str] = []

ROOT_URLCONF = "ws_gateway.urls"
ASGI_APPLICATION = "ws_gateway.asgi.application"

# No DB required for the gateway. The `dummy` backend lets Django start
# cleanly without an actual database connection.
DATABASES = {
    "default": {"ENGINE": "django.db.backends.dummy"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/3")

CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL]},
    }
}

KAFKA_BOOTSTRAP_SERVERS = os.environ.get(
    "KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"
).split(",")
KAFKA_TOPIC_SUBMISSION_COMPLETED = "submission.completed"
KAFKA_CONSUMER_GROUP = "ws-gateway"

USE_TZ = True
LANGUAGE_CODE = "en-us"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
