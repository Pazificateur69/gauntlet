"""Kafka producer used by the api to announce lifecycle events.

We use Kafka (not Redis pub/sub) because:
- consumers can rejoin and replay (ws_gateway restart),
- the topic can grow new consumers (analytics, anti-cheat) without changes
  to the producer.

The producer is a process-singleton. Close it on shutdown via atexit."""
from __future__ import annotations

import atexit
import json
import logging
from typing import Any

from django.conf import settings
from kafka import KafkaProducer
from kafka.errors import KafkaError

logger = logging.getLogger(__name__)

_producer: KafkaProducer | None = None


def _get_producer() -> KafkaProducer:
    global _producer
    if _producer is None:
        _producer = KafkaProducer(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
            acks="all",
            retries=3,
            linger_ms=10,
            max_block_ms=2000,
        )
        atexit.register(_producer.close)
    return _producer


def publish(topic: str, key: str, payload: dict[str, Any]) -> None:
    """Best-effort publish. Logs and continues on failure: the verdict still
    lives in Postgres, so a consumer that comes back can backfill from there."""
    try:
        producer = _get_producer()
        producer.send(topic, value=payload, key=key.encode("utf-8"))
    except KafkaError:
        logger.exception("kafka publish failed (topic=%s key=%s)", topic, key)
