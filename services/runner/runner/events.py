"""Kafka producer for the runner. Emits per-test and lifecycle events that
the ws_gateway consumes and forwards to clients over WebSocket."""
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
            linger_ms=5,
            max_block_ms=2000,
        )
        atexit.register(_producer.close)
    return _producer


def emit(submission_id: int, event: str, **payload: Any) -> None:
    """Send a streaming event for one submission. Non-fatal on failure."""
    body = {"submission_id": submission_id, "event": event, **payload}
    try:
        _get_producer().send(
            settings.KAFKA_TOPIC_SUBMISSION_COMPLETED,
            key=str(submission_id).encode("utf-8"),
            value=body,
        )
    except KafkaError:
        logger.exception("kafka emit failed (submission_id=%s event=%s)", submission_id, event)
