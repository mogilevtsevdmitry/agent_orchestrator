"""Schemas for hierarchical work items and run trees."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CreateWorkItemRequest(BaseModel):
    title: str
    description: str = ""
    kind: str = "task"
    status: str = "pending"
    workspace_id: str | None = None
    parent_work_item_id: str | None = None
    run_id: str | None = None
    depends_on: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class UpdateWorkItemRequest(BaseModel):
    title: str | None = None
    description: str | None = None
    kind: str | None = None
    status: str | None = None
    run_id: str | None = None
    depends_on: list[str] | None = None
    metadata: dict[str, Any] | None = None


class WorkItemResponse(BaseModel):
    id: str
    workspace_id: str | None = None
    parent_work_item_id: str | None = None
    root_work_item_id: str | None = None
    run_id: str | None = None
    title: str
    description: str = ""
    kind: str = "task"
    status: str = "pending"
    depends_on: list[str] = []
    metadata: dict[str, Any] = {}
    created_at: datetime | None = None
    updated_at: datetime | None = None


class WorkItemTreeNodeResponse(WorkItemResponse):
    children: list["WorkItemTreeNodeResponse"] = []


class WorkItemTreeSummaryResponse(BaseModel):
    total_items: int
    leaf_items: int
    linked_runs: int
    statuses: dict[str, int] = {}
    kinds: dict[str, int] = {}


class WorkItemTreeResponse(BaseModel):
    root: WorkItemTreeNodeResponse
    summary: WorkItemTreeSummaryResponse


class WorkItemOrchestrationSummaryResponse(BaseModel):
    work_item_id: str
    aggregate_status: str
    total_items: int
    leaf_items: int
    runnable_leaf_items: int
    blocked_leaf_items: int
    linked_runs: int
    active_runs: int = 0
    concurrency_limit: int = 0
    permission_profile_id: str | None = None
    quality_gates_required: bool = False
    auto_replan_enabled: bool = False
    replan_work_item_id: str | None = None
    work_item_statuses: dict[str, int] = {}
    run_statuses: dict[str, int] = {}


class WorkItemSpawnedRunResponse(BaseModel):
    work_item_id: str
    run_id: str
    parent_run_id: str | None = None
    root_run_id: str | None = None
    status: str


class OrchestrateWorkItemRequest(BaseModel):
    agent: str | None = None
    execution_mode: str | None = None
    dispatch_runs: bool = True
    leaf_only: bool = True
    max_runs: int = 20
    config: dict[str, Any] = Field(default_factory=dict)


class OrchestrateWorkItemResponse(BaseModel):
    root_work_item_id: str
    aggregate_status: str
    runnable_leaf_items: int
    active_runs: int = 0
    concurrency_limit: int = 0
    replan_work_item_id: str | None = None
    spawned_runs: list[WorkItemSpawnedRunResponse] = []
    synced_items: int = 0


class RunTreeNodeResponse(BaseModel):
    id: str
    user_task: str
    status: str
    workspace_id: str | None = None
    parent_run_id: str | None = None
    root_run_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    children: list["RunTreeNodeResponse"] = []


class RunTreeSummaryResponse(BaseModel):
    total_runs: int
    leaf_runs: int
    max_depth: int
    statuses: dict[str, int] = {}


class RunTreeResponse(BaseModel):
    root: RunTreeNodeResponse
    summary: RunTreeSummaryResponse
