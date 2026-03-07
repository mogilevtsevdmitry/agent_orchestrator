"""API request schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateRunRequest(BaseModel):
    user_task: str = Field(min_length=1, description="Task description")
    agent: str | None = Field(None, description="Agent name to use")
    config: dict | None = Field(None, description="Run configuration overrides")


class ApprovalDecision(BaseModel):
    reviewer: str = ""
    comment: str = ""
