"""Kafka → Channels bridge.

Runs as a sidecar process inside the ws_gateway container. Subscribes to the
`submission.completed` topic and forwards each message into the corresponding
Channels group, where the SubmissionConsumer relays it to the WebSocket.

Why a separate process and not e.g. a Channels worker?
  - Kafka consumer state (offset commit, consumer group rebalances) is
    cleaner to manage in a dedicated long-lived process.
  - One bridge per ws_gateway instance is enough — the Channels group layer
    fans out to all subscribers wherever they're connected.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import sys

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "ws_gateway.settings")
django.setup()

from asgiref.sync import async_to_sync  # noqa: E402
from channels.layers import get_channel_layer  # noqa: E402
from django.conf import settings  # noqa: E402
from kafka import KafkaConsumer  # noqa: E402

logger = logging.getLogger("ws_gateway.bridge")


def _group(submission_id) -> str:  # mirrors consumers._group_name
    return f"submission.{submission_id}"


def main() -> None:
    consumer = KafkaConsumer(
        settings.KAFKA_TOPIC_SUBMISSION_COMPLETED,
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id=settings.KAFKA_CONSUMER_GROUP,
        auto_offset_reset="latest",
        enable_auto_commit=True,
        value_deserializer=lambda b: json.loads(b.decode("utf-8")),
    )
    channel_layer = get_channel_layer()

    def _shutdown(*_):
        logger.info("kafka bridge shutting down")
        consumer.close()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    logger.info("kafka bridge online — topic=%s", settings.KAFKA_TOPIC_SUBMISSION_COMPLETED)

    for message in consumer:
        try:
            data = message.value
            sid = data.get("submission_id")
            if sid is None:
                continue
            async_to_sync(channel_layer.group_send)(
                _group(sid),
                {"type": "submission.event", "data": data},
            )
        except Exception:
            logger.exception("failed to forward message")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
    )
    main()
