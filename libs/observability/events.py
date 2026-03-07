"""Event system for audit trail."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from libs.domain.enums import EventType
from libs.domain.schemas import EventSchema


class EventEmitter:
    """Collects events during execution for later persistence."""

    def __init__(self, correlation_id: str | None = None) -> None:
        self.correlation_id = correlation_id or str(uuid.uuid4())
        self._events: list[EventSchema] = []

    def emit(
        self,
        event_type: EventType,
        run_id: str | None = None,
        step_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> EventSchema:
        event = EventSchema(
            event_type=event_type,
            run_id=run_id,
            step_id=step_id,
            payload=payload or {},
            correlation_id=self.correlation_id,
            timestamp=datetime.now(UTC),
        )
        self._events.append(event)
        return event

    @property
    def events(self) -> list[EventSchema]:
        return list(self._events)

    def clear(self) -> None:
        self._events.clear()
