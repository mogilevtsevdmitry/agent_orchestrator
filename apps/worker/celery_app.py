"""Celery application configuration."""

from __future__ import annotations

from celery import Celery

from libs.domain.config import get_settings


def create_celery_app() -> Celery:
    settings = get_settings()

    app = Celery(
        "agent_orchestrator",
        broker=settings.redis_url,
        backend=settings.redis_url,
        include=[
            "apps.worker.tasks.step_tasks",
            "apps.worker.tasks.event_tasks",
        ],
    )

    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_default_queue="default",
        task_queues={
            "high": {"exchange": "high", "routing_key": "high"},
            "default": {"exchange": "default", "routing_key": "default"},
            "low": {"exchange": "low", "routing_key": "low"},
        },
        task_routes={
            "execute_run": {"queue": "default"},
            "execute_step": {"queue": "default"},
            "process_event": {"queue": "low"},
        },
    )

    return app


celery_app = create_celery_app()
