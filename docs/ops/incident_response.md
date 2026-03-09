# Incident Response

## Severity levels

- `SEV-1` — Full outage, data loss risk, or critical user path unavailable.
- `SEV-2` — Significant degradation; workaround exists.
- `SEV-3` — Minor degradation; no immediate business impact.

## Response targets

- `SEV-1`: acknowledge within 5 minutes, mitigation within 30 minutes.
- `SEV-2`: acknowledge within 15 minutes, mitigation within 2 hours.
- `SEV-3`: acknowledge within business day.

## Workflow

1. Detect and acknowledge.
2. Assign incident commander and owner.
3. Stabilize (stop the blast radius).
4. Mitigate and recover.
5. Verify service health (`/health`, `/health/details`, `/health/metrics`).
6. Publish postmortem and action items.

## Communication template

- Summary: what is broken and who is impacted.
- Scope: affected endpoints/workspaces.
- Mitigation: what was done.
- ETA: next update and expected recovery window.
