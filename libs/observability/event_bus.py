"""Redis Streams event bus for async event processing."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import redis.asyncio as aioredis


class RedisEventBus:
    """Publish/subscribe event bus using Redis Streams."""

    def __init__(self, redis_url: str = "redis://localhost:6379/0", stream_prefix: str = "orch") -> None:
        self.redis_url = redis_url
        self.stream_prefix = stream_prefix
        self._client: aioredis.Redis | None = None

    async def connect(self) -> None:
        self._client = aioredis.from_url(self.redis_url, decode_responses=True)

    async def disconnect(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None

    def _stream_name(self, topic: str) -> str:
        return f"{self.stream_prefix}:{topic}"

    async def publish(self, topic: str, payload: dict[str, Any]) -> str:
        """Publish event to a stream. Returns message ID."""
        assert self._client, "Not connected"
        data = {
            "payload": json.dumps(payload),
            "timestamp": datetime.now(UTC).isoformat(),
        }
        msg_id = await self._client.xadd(self._stream_name(topic), data)
        return msg_id

    async def subscribe(
        self,
        topic: str,
        group: str,
        consumer: str,
        count: int = 10,
        block_ms: int = 1000,
    ) -> list[dict[str, Any]]:
        """Read events from a stream as part of a consumer group."""
        assert self._client, "Not connected"
        stream = self._stream_name(topic)

        # Create consumer group if it doesn't exist
        try:
            await self._client.xgroup_create(stream, group, id="0", mkstream=True)
        except aioredis.ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise

        messages = await self._client.xreadgroup(
            group, consumer, {stream: ">"}, count=count, block=block_ms
        )

        events = []
        for _stream_name, entries in messages:
            for msg_id, data in entries:
                payload = json.loads(data.get("payload", "{}"))
                events.append(
                    {
                        "id": msg_id,
                        "topic": topic,
                        "payload": payload,
                        "timestamp": data.get("timestamp", ""),
                    }
                )
        return events

    async def ack(self, topic: str, group: str, message_id: str) -> None:
        """Acknowledge a processed message."""
        assert self._client, "Not connected"
        await self._client.xack(self._stream_name(topic), group, message_id)

    async def get_stream_info(self, topic: str) -> dict[str, Any]:
        """Get stream length and info."""
        assert self._client, "Not connected"
        stream = self._stream_name(topic)
        length = await self._client.xlen(stream)
        return {"stream": stream, "length": length}
