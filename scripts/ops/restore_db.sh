#!/usr/bin/env bash
set -euo pipefail

CONTAINER="${PG_CONTAINER:-orch-postgres}"
DB_NAME="${PG_DATABASE:-agent_orchestrator}"
DB_USER="${PG_USER:-orch_user}"
BACKUP_FILE=""
DROP_RECREATE="false"

usage() {
  cat <<USAGE
Usage: $(basename "$0") --file <backup.dump> [options]

Options:
  --file <path>           Backup file path (.dump) [required]
  --container <name>      Postgres container name (default: ${CONTAINER})
  --db-name <name>        Target database name (default: ${DB_NAME})
  --db-user <name>        Database user (default: ${DB_USER})
  --drop-recreate         Drop and recreate target DB before restore
  -h, --help              Show help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --file)
      BACKUP_FILE="$2"
      shift 2
      ;;
    --container)
      CONTAINER="$2"
      shift 2
      ;;
    --db-name)
      DB_NAME="$2"
      shift 2
      ;;
    --db-user)
      DB_USER="$2"
      shift 2
      ;;
    --drop-recreate)
      DROP_RECREATE="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [[ -z "${BACKUP_FILE}" ]]; then
  echo "--file is required" >&2
  usage
  exit 1
fi

if [[ ! -f "${BACKUP_FILE}" ]]; then
  echo "Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "docker command not found" >&2
  exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -qx "${CONTAINER}"; then
  echo "Postgres container '${CONTAINER}' is not running" >&2
  exit 1
fi

if [[ "${DROP_RECREATE}" == "true" ]]; then
  echo "Dropping/recreating database: ${DB_NAME}"
  docker exec "${CONTAINER}" psql -v ON_ERROR_STOP=1 -U "${DB_USER}" -d postgres \
    -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();" \
    -c "DROP DATABASE IF EXISTS \"${DB_NAME}\";" \
    -c "CREATE DATABASE \"${DB_NAME}\";"
fi

echo "Restoring ${BACKUP_FILE} -> ${DB_NAME}"
cat "${BACKUP_FILE}" | docker exec -i "${CONTAINER}" pg_restore \
  -U "${DB_USER}" \
  -d "${DB_NAME}" \
  --clean \
  --if-exists \
  --no-owner \
  --no-privileges

echo "Restore completed successfully"
