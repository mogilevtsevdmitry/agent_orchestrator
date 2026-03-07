"""Celery tasks for event processing."""

from __future__ import annotations

from typing import Any

from apps.worker.celery_app import celery_app


@celery_app.task(name="process_event")
def process_event(event_type: str, payload: dict[str, Any]) -> dict:
    """Process an event (e.g., send webhook, update metrics)."""
    # Placeholder for event processing logic
    return {"event_type": event_type, "processed": True}
