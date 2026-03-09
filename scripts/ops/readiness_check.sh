#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-}"
RUN_TESTS="true"
ALLOW_DIRTY="false"

usage() {
  cat <<USAGE
Usage: $(basename "$0") [options]

Options:
  --base-url <url>        Run smoke checks against URL (example: http://localhost:8000)
  --skip-tests            Skip test checks
  --allow-dirty           Do not fail if git working tree is dirty
  -h, --help              Show help
USAGE
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --base-url)
      BASE_URL="$2"
      shift 2
      ;;
    --skip-tests)
      RUN_TESTS="false"
      shift
      ;;
    --allow-dirty)
      ALLOW_DIRTY="true"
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

pass() { echo "[PASS] $1"; }
warn() { echo "[WARN] $1"; }
fail() { echo "[FAIL] $1"; exit 1; }

for cmd in uv git bash; do
  command -v "$cmd" >/dev/null 2>&1 || fail "Required command missing: $cmd"
done
pass "Required commands present"

if [[ "${ALLOW_DIRTY}" != "true" ]]; then
  if [[ -n "$(git status --short)" ]]; then
    fail "Git working tree is dirty"
  fi
  pass "Git working tree is clean"
else
  warn "Skipping clean-tree requirement"
fi

if [[ "${RUN_TESTS}" == "true" ]]; then
  uv run pytest tests/unit/test_api_security.py tests/unit/test_db_maintenance.py -q >/dev/null
  pass "Critical ops/security tests passed"
else
  warn "Skipping tests"
fi

if [[ -n "${BASE_URL}" ]]; then
  BASE_URL="${BASE_URL}" scripts/ops/smoke_check.sh >/dev/null
  pass "Smoke checks passed (${BASE_URL})"
else
  warn "Smoke checks skipped (use --base-url to enable)"
fi

if command -v docker >/dev/null 2>&1 && docker ps --format '{{.Names}}' | grep -qx 'orch-postgres'; then
  set +e
  current="$(uv run alembic current 2>/dev/null | awk '{print $1}')"
  heads="$(uv run alembic heads 2>/dev/null | awk '{print $1}')"
  set -e
  if [[ -n "${current}" && -n "${heads}" && "${current}" == "${heads}" ]]; then
    pass "Database migration is at HEAD (${heads})"
  elif [[ -n "${current}" && -n "${heads}" ]]; then
    fail "Database migration is behind HEAD (current='${current}', heads='${heads}')"
  else
    warn "Could not verify migration HEAD (current='${current}', heads='${heads}')"
  fi
else
  warn "Postgres container not running; migration HEAD check skipped"
fi

echo "Readiness check finished"
