# Production Readiness Checklist

## Security

- [ ] `AUTH_ENABLED=true` in production profile.
- [ ] `API_KEYS` and `ADMIN_API_KEYS` rotated and stored securely.
- [ ] RBAC behavior validated (`viewer` cannot write, approval actions require reviewer/admin).

## Reliability

- [ ] Scheduler running (`expire_approvals`, `check_stuck_runs`, `prune_operational_data`).
- [ ] Backup created before release (`scripts/ops/backup_db.sh`).
- [ ] Backup/restore drill succeeded in last 7 days (`scripts/ops/drill_backup_restore.sh`).

## Data + Migrations

- [ ] Alembic migration state is at HEAD.
- [ ] Data retention policy configured (`DATA_RETENTION_DAYS`).
- [ ] Knowledge ingestion/retrieval endpoints tested.

## Observability

- [ ] `/health`, `/health/details`, `/health/metrics` return healthy state.
- [ ] Logs available for API, workers, scheduler.
- [ ] Error-rate and queue backlog monitoring configured.

## Release gate

- [ ] CI green (lint/test/migrations/web build).
- [ ] `scripts/ops/readiness_check.sh` passed.
- [ ] `scripts/ops/smoke_check.sh` passed post-deploy.
- [ ] Rollback owner and rollback steps confirmed.
