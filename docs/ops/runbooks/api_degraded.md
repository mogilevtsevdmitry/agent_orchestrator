# Runbook: API Degraded

## Symptoms

- `/health/details` returns `degraded`
- 5xx errors increase
- p95 latency increases significantly

## Immediate actions

1. Check health endpoints:
   - `GET /health`
   - `GET /health/details`
   - `GET /health/metrics`
2. Identify failing dependency (`database` or `redis`).
3. If DB unhealthy:
   - validate Postgres container/pod status
   - check connection limits and long-running queries
4. If Redis unhealthy:
   - validate Redis process and connectivity
   - check queue backlog and blocked workers

## Containment

- Pause risky writes if data integrity risk exists.
- Scale read replicas/workers if bottleneck is saturation.
- Restart only failing component first (avoid full restarts unless required).

## Recovery verification

- `/health/details` is `ok`
- new runs can be created and dispatched
- no new critical errors in logs for 10 minutes
