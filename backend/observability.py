"""Structured logging, request IDs and simple in-process metrics.

Logs are one JSON object per line so Render (or `docker logs`) can be searched by
request_id. Only whitelisted fields are written: never upload contents, upload
file names or temporary paths.
"""

import json
import logging
import re
import sys
import time
import uuid
from collections import deque
from datetime import datetime, timezone

# Extra fields copied from a log record into the JSON line, in this order.
LOG_FIELDS = (
    "request_id", "method", "route", "status", "latency_ms",
    "media_type", "media_size_bytes", "model", "detections", "frames",
    "error", "returncode",
)

_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in LOG_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                data[field] = value
        if record.exc_info:
            data["exc_type"] = record.exc_info[0].__name__
            data["traceback"] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> logging.Logger:
    """Send every `yolo.*` logger to stdout as JSON lines (once)."""
    logger = logging.getLogger("yolo")
    if not any(getattr(h, "_yolo_json", False) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JsonFormatter())
        handler._yolo_json = True
        logger.addHandler(handler)
    logger.setLevel(level.upper())
    logger.propagate = False
    return logger


def request_id_from(header_value: str | None) -> str:
    """Reuse a caller's X-Request-ID if it is safe, otherwise make a new one."""
    if header_value and _SAFE_REQUEST_ID.match(header_value):
        return header_value
    return uuid.uuid4().hex[:12]


def memory_rss_mb() -> float:
    """Current resident memory of this process in MB (Linux), else peak."""
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    import resource

    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)


class Metrics:
    """Request counters kept in memory; they reset when the process restarts."""

    def __init__(self, window: int = 1000):
        self.started_at = time.time()
        self.requests_total = 0
        self.client_errors_total = 0
        self.server_errors_total = 0
        self.unmatched_requests_total = 0
        self.latency_sum_ms = 0.0
        self.latency_max_ms = 0.0
        self.recent_latencies = deque(maxlen=window)

    def record(self, status: int, latency_ms: float) -> None:
        self.requests_total += 1
        if 400 <= status < 500:
            self.client_errors_total += 1
        elif status >= 500:
            self.server_errors_total += 1
        self.latency_sum_ms += latency_ms
        self.latency_max_ms = max(self.latency_max_ms, latency_ms)
        self.recent_latencies.append(latency_ms)

    def record_unmatched(self) -> None:
        """A request outside the API that matched no route (favicon, probes, bots)."""
        self.unmatched_requests_total += 1

    def snapshot(self) -> dict:
        total = self.requests_total
        recent = sorted(self.recent_latencies)
        p95 = recent[min(len(recent) - 1, int(len(recent) * 0.95))] if recent else 0.0
        errors = self.client_errors_total + self.server_errors_total
        return {
            "uptime_seconds": round(time.time() - self.started_at, 1),
            "requests_total": total,
            "client_errors_total": self.client_errors_total,
            "server_errors_total": self.server_errors_total,
            "unmatched_requests_total": self.unmatched_requests_total,
            "error_rate": round(errors / total, 4) if total else 0.0,
            "latency_ms": {
                "avg": round(self.latency_sum_ms / total, 1) if total else 0.0,
                "p95": round(p95, 1),
                "max": round(self.latency_max_ms, 1),
            },
            "memory_rss_mb": memory_rss_mb(),
        }
