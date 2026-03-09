# Operations Handbook

This directory contains operational procedures required for production operation.

## Structure

- `runbooks/` — incident runbooks and recovery procedures
- `quickstart.md` — быстрый сценарий релиза `pre/deploy/verify/rollback`
- `release_checklist.md` — release checklist with rollback gate
- `incident_response.md` — incident severity matrix and communication flow
- `production_readiness_checklist.md` — final go-live checklist

## Operational scripts

Scripts are located in `scripts/ops/`:

- `backup_db.sh` — create PostgreSQL backup (`pg_dump -Fc`)
- `restore_db.sh` — restore backup (`pg_restore`)
- `drill_backup_restore.sh` — backup/restore drill into temporary database
- `smoke_check.sh` — post-deploy health/smoke checks
- `readiness_check.sh` — pre-release readiness gate checks

## Recommended cadence

- Backup/restore drill: at least weekly (or before major releases)
- Release checklist: required for every production deployment
- Runbook review: monthly
