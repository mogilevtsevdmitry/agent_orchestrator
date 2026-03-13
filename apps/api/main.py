"""Agent Orchestrator REST API."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.middleware.security import APISecurityMiddleware
from apps.api.routers import (
    agents,
    approvals,
    filesystem,
    github,
    health,
    knowledge,
    permissions,
    pipelines,
    providers,
    runs,
    work_items,
    workspaces,
)
from libs.domain.config import get_settings

app = FastAPI(
    title="Agent Orchestrator",
    description="Platform for managing AI agent pipelines",
    version="0.1.0",
)

app.state.settings = get_settings()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(APISecurityMiddleware)

app.include_router(health.router)
app.include_router(agents.router)
app.include_router(runs.router)
app.include_router(approvals.router)
app.include_router(workspaces.router)
app.include_router(providers.router)
app.include_router(github.router)
app.include_router(permissions.router)
app.include_router(knowledge.router)
app.include_router(filesystem.router)
app.include_router(pipelines.router)
app.include_router(pipelines.templates_router)
app.include_router(pipelines.pipeline_runs_router)
app.include_router(work_items.router)
