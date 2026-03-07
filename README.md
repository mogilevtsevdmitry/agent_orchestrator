# Agent Orchestrator Platform V3

Platform for managing and orchestrating AI agents with sequential/DAG pipelines, state machine execution, approval gates, policy engine, memory, billing and multi-tenant support.

## Stack

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2.0, Alembic
- **LLM:** LiteLLM (unified proxy for 100+ providers)
- **Database:** PostgreSQL 16
- **Queue:** Celery + Redis
- **CLI:** Typer + Rich
- **Web UI:** React + Vite + TypeScript + Tailwind CSS

## Quick Start

```bash
# 1. Install dependencies
uv sync

# 2. Start infrastructure
docker compose -f infra/docker/docker-compose.yml up -d

# 3. Run migrations
alembic upgrade head

# 4. Initialize workspace
orch init

# 5. Scan agents
orch registry scan

# 6. Create a run
orch run create "Your task description"
```

## Project Structure

```
apps/           # Applications (API, CLI, Worker, Scheduler, Web UI)
libs/           # Shared libraries (domain, engine, registry, runtime, etc.)
infra/          # Infrastructure (Docker, K8s)
tests/          # Tests (unit, integration, e2e)
docs/           # Documentation and ADRs
```

## Configuration

Set `ORCHESTRATOR_ROOT_DIR` to specify the workspace root (default: `~/.agent_orchestrator`).
See `.env.example` for all available environment variables.
