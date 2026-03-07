"""API response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AgentResponse(BaseModel):
    name: str
    version: str
    description: str
    capabilities: list[str]
    model_name: str
    temperature: float
    max_tokens: int


class RunResponse(BaseModel):
    id: str
    user_task: str
    status: str
    config: dict[str, Any] | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class StepResponse(BaseModel):
    id: str
    agent_name: str
    instruction: str
    status: str
    order: int
    started_at: datetime | None = None
    completed_at: datetime | None = None


class RunDetailResponse(BaseModel):
    run: RunResponse
    steps: list[StepResponse]


class EventResponse(BaseModel):
    id: str
    event_type: str
    run_id: str | None = None
    step_id: str | None = None
    payload: dict[str, Any] = {}
    timestamp: datetime | None = None


class ApprovalResponse(BaseModel):
    id: str
    step_id: str
    run_id: str
    status: str
    reviewer: str | None = None
    comment: str | None = None
    decided_at: datetime | None = None
    expires_at: datetime | None = None


class UsageResponse(BaseModel):
    run_id: str
    total_tokens_in: int
    total_tokens_out: int
    total_cost: float
    steps: list[dict[str, Any]]


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"
