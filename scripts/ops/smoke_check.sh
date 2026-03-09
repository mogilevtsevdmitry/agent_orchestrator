#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
API_KEY="${API_KEY:-}"
TENANT_ID="${TENANT_ID:-default}"
USER_ROLES="${USER_ROLES:-admin}"

check_endpoint() {
  local name="$1"
  local path="$2"
  local code
  code="$(curl -sS -o /dev/null -w "%{http_code}" "${BASE_URL}${path}")"
  if [[ "${code}" != "200" ]]; then
    echo "[FAIL] ${name}: expected 200, got ${code}" >&2
    return 1
  fi
  echo "[OK] ${name}"
}

check_auth_endpoint() {
  local name="$1"
  local path="$2"
  local code
  code="$(curl -sS -o /dev/null -w "%{http_code}" \
    -H "X-API-Key: ${API_KEY}" \
    -H "X-Tenant-Id: ${TENANT_ID}" \
    -H "X-User-Roles: ${USER_ROLES}" \
    "${BASE_URL}${path}")"
  if [[ "${code}" != "200" ]]; then
    echo "[FAIL] ${name}: expected 200, got ${code}" >&2
    return 1
  fi
  echo "[OK] ${name}"
}

echo "Running smoke checks against ${BASE_URL}"
check_endpoint "health" "/health"
check_endpoint "health details" "/health/details"
check_endpoint "health metrics" "/health/metrics"

if [[ -n "${API_KEY}" ]]; then
  check_auth_endpoint "list runs (auth)" "/api/v1/runs"
else
  echo "[SKIP] authenticated check (set API_KEY env to enable)"
fi

echo "Smoke checks passed"
