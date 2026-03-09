# Runbook: Worker Queue Backlog

## Symptoms

- Runs remain in `ready` for extended time.
- Queue length grows continuously.
- Worker throughput drops.

## Diagnosis

1. Check worker process availability.
2. Inspect queue depth and oldest task age.
3. Check worker logs for repeated task failures.
4. Verify Redis health and connectivity.

## Mitigation

1. Scale worker replicas/processes.
2. Restart unhealthy workers.
3. If poison tasks exist, isolate and route to low-priority queue.
4. Confirm retries are not creating runaway loops.

## Verification

- Queue depth trends down.
- `ready -> running` transition latency normalizes.
- No sustained task failure loop.
