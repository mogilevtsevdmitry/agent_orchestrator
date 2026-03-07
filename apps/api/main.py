"""Agent Orchestrator REST API."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from apps.api.routers import agents, approvals, health, runs

app = FastAPI(
    title="Agent Orchestrator",
    description="Platform for managing AI agent pipelines",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(agents.router)
app.include_router(runs.router)
app.include_router(approvals.router)
