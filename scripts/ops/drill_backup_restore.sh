#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONTAINER="${PG_CONTAINER:-orch-postgres}"
SOURCE_DB="${PG_DATABASE:-agent_orchestrator}"
DB_USER="${PG_USER:-orch_user}"
BACKUP_DIR="${BACKUP_DIR:-backups/drills}"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
DRILL_DB="${SOURCE_DB}_drill_${TS}"
BACKUP_FILE="${BACKUP_DIR}/${SOURCE_DB}_${TS}.dump"

cleanup() {
  if docker ps --format '{{.Names}}' | grep -qx "${CONTAINER}"; then
    docker exec "${CONTAINER}" psql -v ON_ERROR_STOP=1 -U "${DB_USER}" -d postgres \
      -c "DROP DATABASE IF EXISTS \"${DRILL_DB}\";" >/dev/null 2>&1 || true
  fi
}

trap cleanup EXIT

echo "[1/5] Creating production backup snapshot"
"${SCRIPT_DIR}/backup_db.sh" \
  --container "${CONTAINER}" \
  --db-name "${SOURCE_DB}" \
  --db-user "${DB_USER}" \
  --output-file "${BACKUP_FILE}"

echo "[2/5] Creating temporary drill database: ${DRILL_DB}"
docker exec "${CONTAINER}" psql -v ON_ERROR_STOP=1 -U "${DB_USER}" -d postgres \
  -c "CREATE DATABASE \"${DRILL_DB}\";"

echo "[3/5] Restoring backup into temporary drill database"
"${SCRIPT_DIR}/restore_db.sh" \
  --container "${CONTAINER}" \
  --db-name "${DRILL_DB}" \
  --db-user "${DB_USER}" \
  --file "${BACKUP_FILE}"

echo "[4/5] Verifying restored schema"
HAS_RUNS_TABLE="$(docker exec "${CONTAINER}" psql -At -U "${DB_USER}" -d "${DRILL_DB}" -c "SELECT to_regclass('public.runs') IS NOT NULL;")"
if [[ "${HAS_RUNS_TABLE}" != "t" ]]; then
  echo "Verification failed: runs table missing in restored DB" >&2
  exit 1
fi

echo "[5/5] Backup/restore drill passed"
echo "Backup used: ${BACKUP_FILE}"
