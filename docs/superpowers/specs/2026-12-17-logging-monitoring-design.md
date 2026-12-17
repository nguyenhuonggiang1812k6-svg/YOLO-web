# Week 6: Logging, monitoring and debugging (design)

## Why

Week 6 asks that a failed browser request can be traced from the frontend message,
through backend logs, to the Render logs; that common failures return actionable
errors; and that the team has a troubleshooting guide and an incident report.

## Approved design

**Backend**
- Structured JSON logs, one access line per request: `ts`, `level`, `request_id`,
  `method`, `route`, `status`, `latency_ms`, plus `media_type`, `media_size_bytes`,
  `model`, `detections`, `frames` when relevant. Never log file contents, upload
  file names or temporary paths.
- Request ID: reuse a safe incoming `X-Request-ID`, else generate a short one.
  Returned in the `X-Request-ID` header (exposed via CORS) and in every error body.
- Clear errors: model load failure (service stays up, `/ready` 503, detect 503),
  inference failure, video encoding failure, temp-file cleanup failure (logged,
  never crashes). Unhandled errors return 500 with a generic message + request ID.
- `/ready` reports model readiness; Render's health check moves to `/ready`.
- `/api/metrics`: request count, 4xx/5xx counts, error rate, latency avg/p95/max,
  memory RSS, uptime, model status. Health/ready/metrics calls are not counted.
  CPU and restart count come from Render's Metrics and Events tabs; each start
  also writes a `startup` log line.

**Frontend**
- Error messages show the backend message and `(mã: <request id>)`. Network
  failures say the backend may be waking up.

**Docs**
- `docs/troubleshooting.md`: decision tree (reproduce, collect evidence, isolate
  layer, fix, test, document) and the 7 scenarios from the brief.
- `docs/incident-report.md`: controlled incident on Render (wrong `CORS_ORIGINS`),
  written after doing it with the user.

## Non-goals

External monitoring services, log shipping, Prometheus.
