FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential libpq-dev curl \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install -r requirements.txt

COPY . /app

RUN groupadd --system app && useradd --system --gid app --no-create-home app \
 && chown -R app:app /app
USER app

EXPOSE 8000

CMD ["sh", "-c", "python manage.py makemigrations core --noinput && python manage.py migrate --noinput && gunicorn gauntlet.wsgi:application --bind 0.0.0.0:8000 --workers 3"]
