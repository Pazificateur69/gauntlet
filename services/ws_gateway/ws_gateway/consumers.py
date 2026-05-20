"""WebSocket consumer that fans events for one submission to subscribed
clients. The events themselves arrive via the Channels group, written by
`ws_gateway.kafka_consumer`."""
from __future__ import annotations

import logging

from channels.generic.websocket import AsyncJsonWebsocketConsumer

logger = logging.getLogger(__name__)


def _group_name(submission_id: str | int) -> str:
    return f"submission.{submission_id}"


class SubmissionConsumer(AsyncJsonWebsocketConsumer):
    """Subscribe to live events for one submission.

    Path: ws://host/ws/submissions/<submission_id>/

    Messages sent to the client:
        { "event": "compiling" }
        { "event": "test_started",  "index": 1, "of": 10 }
        { "event": "test_finished", "index": 1, "verdict": "AC", "runtime_ms": 42 }
        { "event": "completed",     "verdict": "ACCEPTED", "score": 100 }
    """

    async def connect(self) -> None:
        self.submission_id = self.scope["url_route"]["kwargs"]["submission_id"]
        self.group = _group_name(self.submission_id)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()
        await self.send_json({"event": "connected", "submission_id": int(self.submission_id)})

    async def disconnect(self, close_code: int) -> None:
        try:
            await self.channel_layer.group_discard(self.group, self.channel_name)
        except Exception:
            logger.exception("group_discard failed")

    # Channel-layer event handler. The Kafka bridge calls
    # group_send(group, {"type": "submission.event", "data": {...}}).
    async def submission_event(self, message: dict) -> None:
        await self.send_json(message.get("data", {}))
