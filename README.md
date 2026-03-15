# Agent Orchestrator Platform V3

Explainable autonomous orchestration platform for managing and orchestrating AI agents with sequential/DAG pipelines, visual pipeline builder, state machine execution, approval gates, policy engine, decision tracing, memory, billing and multi-tenant support.

## Stack

- **Backend:** Python 3.12+, FastAPI, SQLAlchemy 2.0 (async), Alembic
- **LLM:** LiteLLM SDK (OpenAI, Anthropic, OpenRouter, 100+ providers) + Claude CLI provider (OAuth token)
- **Database:** PostgreSQL 16
- **Queue:** Celery + Redis
- **CLI:** Typer + Rich
- **Web UI:** React 18 + Vite + TypeScript + Tailwind CSS v4 + Radix UI

## Prerequisites

- Python 3.12+
- Node.js 18+ (for Web UI)
- [uv](https://docs.astral.sh/uv/) (package manager)
- Docker & Docker Compose

## Quick Start

```bash
# 1. Clone and install dependencies
uv sync --extra dev

# 2. Configure environment
cp .env.example .env
# Edit .env — set at least one LLM provider key:
#   OPENAI_API_KEY, ANTHROPIC_API_KEY, OPENROUTER_API_KEY,
#   or CLAUDE_CLI_OAUTH_TOKEN (from: claude setup-token)

# 3. Start infrastructure (PostgreSQL + Redis)
docker compose -f infra/docker/docker-compose.yml up -d postgres redis

# 4. Run database migrations
uv run alembic upgrade head

# 5. Initialize workspace and example agents
uv run orch init

# 6. Scan agents into registry
uv run orch registry scan

# 7. Install frontend dependencies (first time only)
cd apps/web && npm install && cd ../..
```

## Running the Platform

Start all three components in separate terminals:

```bash
# Terminal 1 — API Server
uv run uvicorn apps.api.main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2 — Celery Worker (executes pipeline steps)
uv run celery -A apps.worker.celery_app:celery_app worker -l info -Q default

# Terminal 3 — Web UI
cd apps/web && npm run dev -- --port 5180
```

After starting, open in your browser:


| URL                                                          | Description                                                      |
| ------------------------------------------------------------ | ---------------------------------------------------------------- |
| [http://localhost:5180](http://localhost:5180)               | **Web UI** — dashboard, agents, runs, pipeline builder           |
| [http://localhost:8000/docs](http://localhost:8000/docs)     | **Swagger UI** — interactive API documentation with "Try it out" |
| [http://localhost:8000/redoc](http://localhost:8000/redoc)   | **ReDoc** — alternative readable API docs                        |
| [http://localhost:8000/health](http://localhost:8000/health) | Health check endpoint                                            |


### Swagger UI

Swagger UI (`/docs`) provides a full interactive interface where you can:

- **Agents** — view registered agents, scan the agents directory
- **Runs** — create, list, inspect, pause/resume/cancel runs
- **Approvals** — list pending approvals, approve or reject
- **Events** — view event log for a run
- **Usage** — token and cost breakdown per run

## Web UI

Full-featured React dashboard for managing agents, runs, pipelines, providers and monitoring.

> The Vite dev server proxies `/api` and `/health` requests to the API at `localhost:8000`.

### Features


| Page                    | Description                                                                            |
| ----------------------- | -------------------------------------------------------------------------------------- |
| **Dashboard**           | Summary cards (active, paused, pending approvals, health), recent runs list             |
| **Agents**              | Agent cards grid, scan directory, agent detail dialog with model/provider config        |
| **Runs**                | Runs table with status filter, create new run with visual pipeline builder              |
| **Run Detail**          | Tabs: Steps, Events, Logs, Artifacts, Usage/cost, **Why** (decision trace)             |
| **Providers**           | LLM provider management (OpenAI, Anthropic, OpenRouter, Claude CLI), health check      |
| **Knowledge**           | Knowledge base management for RAG context grounding                                    |
| **Approvals**           | Pending/All tabs, approve/reject with reviewer name and comment                        |
| **Settings**            | System health status, API configuration                                                |
| **Pipeline Builder**    | Visual DAG editor with drag & drop nodes, conditions, save/load templates              |


### Themes

Light and dark themes with system preference detection. Toggle via the palette icon in the header.

### Production Build

```bash
cd apps/web && npm run build
# Output: apps/web/dist/ — serve with nginx or any static file server
```

---

## CLI Usage

```bash
# Workspace management
uv run orch init                              # Initialize root directory structure
uv run orch config show                       # Show current settings

# Agent registry
uv run orch registry scan                     # Scan agents/ directory, sync with DB
uv run orch registry list                     # List all agents (table)
uv run orch registry show <agent_name>        # Show agent details

# Run management
uv run orch run create "Your task here"       # Create and queue a run
uv run orch run create "Task" --agent dev     # Create with specific agent
uv run orch run list                          # List all runs
uv run orch run status <run_id>               # Detailed run + steps status
uv run orch run logs <run_id>                 # Event log for a run
```

## API Endpoints


| Method   | Endpoint                              | Description                                |
| -------- | ------------------------------------- | ------------------------------------------ |
| `GET`    | `/health`                             | Health check                               |
| **Agents** | | |
| `GET`    | `/api/v1/agents`                      | List agents                                |
| `GET`    | `/api/v1/agents/{name}`               | Agent details                              |
| `POST`   | `/api/v1/agents/scan`                 | Re-scan agents directory                   |
| **Runs** | | |
| `POST`   | `/api/v1/runs`                        | Create a run                               |
| `GET`    | `/api/v1/runs`                        | List runs (filter: `?status=running`)      |
| `GET`    | `/api/v1/runs/{id}`                   | Run details with steps                     |
| `POST`   | `/api/v1/runs/{id}/pause`             | Pause a running run                        |
| `POST`   | `/api/v1/runs/{id}/resume`            | Resume a paused run                        |
| `POST`   | `/api/v1/runs/{id}/cancel`            | Cancel a run                               |
| `GET`    | `/api/v1/runs/{id}/events`            | Event log                                  |
| `GET`    | `/api/v1/runs/{id}/usage`             | Token usage and cost                       |
| `GET`    | `/api/v1/runs/{id}/decisions`         | Decision trace (why the system decided)    |
| `GET`    | `/api/v1/runs/{id}/summary`           | Run summary with decision statistics       |
| **Pipelines** | | |
| `POST`   | `/api/v1/pipelines`                   | Create pipeline definition                 |
| `GET`    | `/api/v1/pipelines`                   | List pipelines                             |
| `GET`    | `/api/v1/pipelines/templates`         | List pipeline templates                    |
| `POST`   | `/api/v1/pipelines/templates`         | Create pipeline template                   |
| `POST`   | `/api/v1/pipelines/templates/{id}/use`| Create pipeline from template              |
| `POST`   | `/api/v1/pipelines/{id}/run`          | Run a pipeline                             |
| **Providers** | | |
| `GET`    | `/api/v1/providers`                   | List LLM providers                         |
| `POST`   | `/api/v1/providers`                   | Create provider                            |
| `PATCH`  | `/api/v1/providers/{id}`              | Update provider                            |
| `POST`   | `/api/v1/providers/{id}/health`       | Health check a provider                    |
| **Approvals** | | |
| `GET`    | `/api/v1/approvals`                   | List approvals (filter: `?status=pending`) |
| `POST`   | `/api/v1/approvals/{id}/approve`      | Approve                                    |
| `POST`   | `/api/v1/approvals/{id}/reject`       | Reject                                     |


## Project Structure

```
apps/
  api/              # FastAPI application (routers, schemas, middleware)
  cli/              # Typer CLI (orch command)
  worker/           # Celery workers for async step execution
  scheduler/        # Periodic jobs (approval expiry, stuck run detection)
  web/              # React frontend (Vite + TypeScript + Tailwind CSS v4 + Radix UI)
libs/
  domain/           # Domain models, enums, DB (SQLAlchemy ORM), config
  registry/         # Agent Registry — filesystem loader, contracts
  engine/           # Execution Engine — state machine, executor, DAG, retry, approval
  runtime/          # LLM Service (LiteLLM + Claude CLI), Artifact Store
  planner/          # Planner (LLM-based decomposition), Router, Validator
  policies/         # Policy Engine (spend limits, tool grants, file access)
  providers/        # LLM Provider management (CRUD, health check, routing)
  billing/          # Cost analytics, Budget Guard
  observability/    # Events, logging, evaluator, quality tracker, event bus, decision tracing
  memory/           # Memory Layer (planned — pgvector retrieval)
infra/
  docker/           # Docker Compose (PostgreSQL, Redis, LiteLLM proxy)
tests/
  unit/             # 130 unit tests
docs/
  examples/         # Example agent definitions and contracts
```

## Agent Definition

Agents live in `~/.agent_orchestrator/agents/<name>/`:

```
agents/
  developer/
    agent.yaml            # Metadata, capabilities, model profile
    system_prompt.md      # System prompt for LLM
    contracts/
      input.schema.json   # Input validation (JSON Schema)
      output.schema.json  # Output validation (JSON Schema)
    materials/            # Additional docs, guidelines
```

Example `agent.yaml`:

```yaml
name: developer
description: "Software developer agent"
capabilities: [coding, testing, review]
model_profile:
  model_name: gpt-4o-mini
  temperature: 0.3
  max_tokens: 4096
tool_grants: [file_write, file_read, shell_execute]
policies:
  max_tokens_per_step: 8000
  allowed_paths: ["workspace/"]
```

## Configuration

All settings are managed via environment variables (`.env` file):


| Variable                | Default                    | Description                      |
| ----------------------- | -------------------------- | -------------------------------- |
| `ORCHESTRATOR_ROOT_DIR` | `~/.agent_orchestrator`    | Root workspace directory         |
| `DATABASE_URL`          | `postgresql+asyncpg://...` | PostgreSQL connection string     |
| `REDIS_URL`             | `redis://localhost:6379/0` | Redis connection string          |
| `DEFAULT_MODEL`         | `gpt-4o-mini`              | Default LLM model                |
| `OPENAI_API_KEY`        | *(empty)*                  | OpenAI API key                   |
| `ANTHROPIC_API_KEY`     | *(empty)*                  | Anthropic (Claude) API key       |
| `OPENROUTER_API_KEY`    | *(empty)*                  | OpenRouter API key (200+ models) |
| `CLAUDE_CLI_OAUTH_TOKEN`| *(empty)*                  | Claude CLI OAuth token (from `claude setup-token`) |
| `LITELLM_API_BASE`      | *(empty)*                  | Optional: LiteLLM proxy URL      |
| `AUTH_ENABLED`          | `false`                    | Enable API key auth + RBAC       |
| `API_KEYS`              | *(empty)*                  | Comma-separated user API keys    |
| `ADMIN_API_KEYS`        | *(empty)*                  | Comma-separated admin API keys   |
| `DEFAULT_TENANT_ID`     | `default`                  | Fallback tenant id               |
| `DATA_RETENTION_DAYS`   | `30`                       | Retention for events/logs data   |


### LLM Providers

LLM providers are managed via Web UI (**Providers** page) or API. Each provider has a type, API key, and default model.

Supported provider types:

| Type         | Description                                   | Auth                          |
| ------------ | --------------------------------------------- | ----------------------------- |
| `openai`     | OpenAI (GPT-4o, o1, ...)                      | `OPENAI_API_KEY`              |
| `anthropic`  | Anthropic (Claude Sonnet, Opus, Haiku)         | `ANTHROPIC_API_KEY`           |
| `openrouter` | OpenRouter — 200+ models via single key        | `OPENROUTER_API_KEY`          |
| `ollama`     | Local models via Ollama                        | No key needed                 |
| `claude_cli` | Claude Code CLI (OAuth token, no API key)      | `CLAUDE_CLI_OAUTH_TOKEN`      |
| `custom`     | Any OpenAI-compatible API                      | Custom API key + base URL     |

#### Claude CLI Provider

Uses the `claude` CLI as a subprocess instead of HTTP API. Works with OAuth tokens from `claude setup-token` — no API key needed:

```bash
# Get OAuth token
claude setup-token

# Add to .env
CLAUDE_CLI_OAUTH_TOKEN=sk-ant-oat01-...
```

Model names in `agent.yaml` follow LiteLLM format:


| Provider   | Model name example                                                          |
| ---------- | --------------------------------------------------------------------------- |
| OpenAI     | `gpt-4o-mini`, `gpt-4o`, `o1-mini`                                          |
| Anthropic  | `anthropic/claude-sonnet-4-20250514`, `anthropic/claude-3-5-haiku-20241022` |
| OpenRouter | `openrouter/google/gemini-2.0-flash`, `openrouter/meta-llama/llama-3-70b`   |
| Claude CLI | `claude-sonnet-4-5-20250929`, `claude-opus-4-5-20250918`                    |

### API Security

When `AUTH_ENABLED=true`, all API routes except `/health`, `/docs`, `/redoc`, `/openapi.json` require:

- `X-API-Key` — key from `API_KEYS` or `ADMIN_API_KEYS`
- `X-Tenant-Id` — optional tenant id (`DEFAULT_TENANT_ID` is used if absent)
- `X-User-Roles` — optional comma-separated roles (`owner,admin,operator,reviewer,viewer`)

`POST/PUT/PATCH/DELETE` require write-capable roles.  
Approval decisions (`/api/v1/approvals/{id}/approve|reject`) require reviewer/admin privileges.


## Operations

Operational procedures are documented in:

- `docs/ops/README.md`
- `docs/ops/quickstart.md`
- `docs/ops/release_checklist.md`
- `docs/ops/incident_response.md`
- `docs/ops/production_readiness_checklist.md`
- `docs/ops/runbooks/*.md`

Environment profiles:

- `config/profiles/staging.env.example`
- `config/profiles/production.env.example`

Production helper scripts:

```bash
# Create DB backup (custom pg_dump format)
scripts/ops/backup_db.sh --output-dir backups/manual

# Restore backup to target DB
scripts/ops/restore_db.sh --file backups/manual/<backup>.dump --db-name agent_orchestrator

# Run backup/restore drill (restores into temporary DB)
scripts/ops/drill_backup_restore.sh

# Post-deploy smoke checks
scripts/ops/smoke_check.sh

# Final pre-release readiness gate
scripts/ops/readiness_check.sh
```

## Running Tests

```bash
# All tests (no Docker required)
uv run pytest tests/ -q

# With coverage
uv run pytest tests/ --cov=libs --cov=apps --cov-report=term-missing
```

## Architecture Highlights

- **State Machine** — strict lifecycle for Runs (`created -> ready -> running -> completed/failed`) and Steps with enforced transitions
- **DAG Executor** — fan-out/fan-in pipelines with topological sort, cycle detection, conditional branching
- **Visual Pipeline Builder** — drag & drop node editor with save/load templates
- **Decision Trace** — explainable AI: captures why the system made each decision (Why tab)
- **Policy Engine** — pre/post checks for spend limits, tool grants, file access boundaries
- **Approval Gates** — human-in-the-loop steps with TTL expiration
- **Budget Guard** — per-run cost monitoring with warning (70%), critical (90%), exceeded (100%) thresholds and model downgrade
- **Capability Router** — agent selection by capability match score + quality score
- **LLM Providers** — LiteLLM SDK + Claude CLI, managed via UI with health checks
- **Multi-tenant RBAC** — tenant isolation with owner/admin/operator/reviewer/viewer roles
- **Event Sourcing** — full audit trail of every state transition, LLM call, and artifact creation
