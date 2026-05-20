FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends libpq-dev gcc \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install -r requirements.txt

# IMPORTANT — the runner needs the same Django models (it writes verdicts to
# the same Postgres as the api). To keep one source of truth without coupling
# the services at the package level, we copy the api's `core` app into the
# runner image under the same name. The compose file sets the build context
# to repo root so these paths resolve.
COPY services/api/core /app/core
COPY services/runner/runner /app/runner
COPY sandbox /app/sandbox

ENV DJANGO_SETTINGS_MODULE=runner.django_settings \
    PYTHONPATH=/app

# The runner does NOT run as root inside the worker container, but it DOES
# need access to the host docker socket — we mount /var/run/docker.sock in
# compose. We pre-create the group with a placeholder GID; entrypoint fixes
# the GID to match the host's docker group at runtime.
RUN groupadd --gid 999 docker-host || true \
 && useradd --uid 1001 --gid docker-host --no-create-home --shell /sbin/nologin worker

COPY services/runner/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD ["celery", "-A", "runner.celery_app", "worker", "-Q", "runner", "--concurrency", "4", "--loglevel", "INFO"]
