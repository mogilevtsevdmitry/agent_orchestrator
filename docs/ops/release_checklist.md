# Release Checklist

## Pre-deploy

1. `git status` is clean on release branch.
2. CI is green (lint, tests, migrations, web build).
3. Database migration plan reviewed.
4. Backup created using `scripts/ops/backup_db.sh`.
5. Rollback strategy prepared (previous image/tag + migration rollback decision).

## Deploy

1. Deploy API and workers.
2. Run migrations (`alembic upgrade head`).
3. Validate scheduler is running.
4. Execute `scripts/ops/smoke_check.sh`.

## Post-deploy

1. Verify `/health/details` and `/health/metrics`.
2. Verify queue consumption and run execution.
3. Verify approval flow and knowledge retrieval endpoints.
4. Monitor error rate and latency for 30 minutes.

## Rollback gate

Rollback if any of:

- smoke checks fail
- sustained error spike > 5 minutes
- run execution broken for new runs
- migration compatibility issue detected
