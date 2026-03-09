#!/usr/bin/env bash
set -euo pipefail

CONTAINER="${PG_CONTAINER:-orch-postgres}"
DB_NAME="${PG_DATABASE:-agent_orchestrator}"
DB_USER="${PG_USER:-orch_user}"
OUTPUT_DIR="${BACKUP_DIR:-backups}"
OUTPUT_FILE=""

usage() {
  cat <<USAGE
Usage: $(basename "$0") [options]

Options:
  --container <name>      Postgres container name (default: ${CONTAINER})
  --db-name <name>        Database name (default: ${DB_NAME})
  --db-user <name>        Database user (default: ${DB_USER})
  --output-dir <path>     Directory for backup file (default: ${OUTPUT_DIR})
  --output-file <path>    Exact backup file path (.dump)
  -h, --help              Show help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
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
    --output-dir)
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --output-file)
      OUTPUT_FILE="$2"
      shift 2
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

if ! command -v docker >/dev/null 2>&1; then
  echo "docker command not found" >&2
  exit 1
fi

if ! docker ps --format '{{.Names}}' | grep -qx "${CONTAINER}"; then
  echo "Postgres container '${CONTAINER}' is not running" >&2
  exit 1
fi

if [[ -z "${OUTPUT_FILE}" ]]; then
  mkdir -p "${OUTPUT_DIR}"
  ts="$(date -u +%Y%m%dT%H%M%SZ)"
  OUTPUT_FILE="${OUTPUT_DIR}/${DB_NAME}_${ts}.dump"
else
  mkdir -p "$(dirname "${OUTPUT_FILE}")"
fi

echo "Creating backup: ${OUTPUT_FILE}"
docker exec "${CONTAINER}" pg_dump -U "${DB_USER}" -d "${DB_NAME}" -Fc > "${OUTPUT_FILE}"

if command -v sha256sum >/dev/null 2>&1; then
  sha256sum "${OUTPUT_FILE}" > "${OUTPUT_FILE}.sha256"
else
  shasum -a 256 "${OUTPUT_FILE}" > "${OUTPUT_FILE}.sha256"
fi

echo "Backup created successfully"
echo "BACKUP_FILE=${OUTPUT_FILE}"
echo "CHECKSUM_FILE=${OUTPUT_FILE}.sha256"
