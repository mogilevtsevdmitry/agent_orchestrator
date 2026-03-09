# Runbook: Backup & Restore

## Create backup

```bash
scripts/ops/backup_db.sh --output-dir backups/manual
```

## Restore backup (target DB)

```bash
scripts/ops/restore_db.sh --file backups/manual/<file>.dump --db-name agent_orchestrator
```

## Full drill (recommended)

```bash
scripts/ops/drill_backup_restore.sh
```

The drill creates a temporary database, restores backup, validates schema (`runs` table), and cleans up.

## Safety notes

- Prefer restoring into a temporary DB for validation.
- Use `--drop-recreate` only when you intentionally replace target DB.
- Keep checksum files (`.sha256`) alongside backups.
