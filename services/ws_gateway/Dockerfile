FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install -r requirements.txt

COPY . /app

RUN groupadd --system app && useradd --system --gid app --no-create-home app \
 && chown -R app:app /app
USER app

EXPOSE 8001

# Daphne for ASGI + a sidecar process inside the container that consumes
# Kafka events and forwards them onto the Channels group. We use a tiny
# supervisor pattern via `sh -c "kafka_consumer & exec daphne"`.
CMD ["sh", "-c", "python -m ws_gateway.kafka_consumer & exec daphne -b 0.0.0.0 -p 8001 ws_gateway.asgi:application"]
