import json
import logging
import os
import re
import subprocess
import sys

import pytest

import main
from observability import JsonFormatter

SAFE_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.fixture
def logs():
    handler = ListHandler()
    logger = logging.getLogger("yolo")
    logger.addHandler(handler)
    yield handler.records
    logger.removeHandler(handler)


def _access(records, route):
    return [r for r in records if r.name == "yolo.access" and r.route == route]


# --- request ID -----------------------------------------------------------

def test_response_has_request_id_header(client):
    response = client.get("/api/limits")
    assert SAFE_ID.match(response.headers["x-request-id"])


def test_incoming_request_id_is_reused(client):
    response = client.get("/api/limits", headers={"X-Request-ID": "trace-abc-123"})
    assert response.headers["x-request-id"] == "trace-abc-123"


def test_unsafe_incoming_request_id_is_replaced(client):
    response = client.get("/api/limits", headers={"X-Request-ID": "bad id <script>"})
    rid = response.headers["x-request-id"]
    assert rid != "bad id <script>"
    assert SAFE_ID.match(rid)


def test_error_body_includes_request_id(client):
    response = client.post(
        "/api/detect/image",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400
    assert response.json()["request_id"] == response.headers["x-request-id"]


def test_request_id_header_exposed_to_browser(client):
    response = client.get("/api/limits", headers={"Origin": "http://localhost:5173"})
    exposed = response.headers["access-control-expose-headers"].lower()
    assert "x-request-id" in exposed


# --- structured logs ------------------------------------------------------

def test_access_log_has_request_fields(client, bus_jpg_bytes, logs):
    response = client.post(
        "/api/detect/image",
        files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    (record,) = _access(logs, "/api/detect/image")
    assert record.request_id == response.headers["x-request-id"]
    assert record.method == "POST"
    assert record.status == 200
    assert record.latency_ms >= 0
    assert record.media_type == "image/jpeg"
    assert record.media_size_bytes == len(bus_jpg_bytes)
    assert record.model == main.MODEL_NAME
    assert record.detections == response.json()["total_detections"]


def test_logs_never_contain_upload_filename(client, bus_jpg_bytes, logs):
    client.post(
        "/api/detect/image",
        files={"file": ("my-private-photo.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    formatter = JsonFormatter()
    for record in logs:
        assert "my-private-photo" not in formatter.format(record)


def test_json_formatter_outputs_one_json_object():
    record = logging.LogRecord("yolo.access", logging.INFO, __file__, 1, "request", None, None)
    record.request_id = "abc12345"
    record.status = 200
    data = json.loads(JsonFormatter().format(record))
    assert data["level"] == "INFO"
    assert data["message"] == "request"
    assert data["request_id"] == "abc12345"
    assert data["status"] == 200
    assert "ts" in data


# --- clear errors ---------------------------------------------------------

def test_inference_failure_returns_clear_500(client, bus_jpg_bytes, monkeypatch, logs):
    def boom(*args, **kwargs):
        raise RuntimeError("internal detail /tmp/secret")

    monkeypatch.setattr(main.model, "detect", boom)
    response = client.post(
        "/api/detect/image",
        files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    assert response.status_code == 500
    body = response.json()
    assert body["detail"] == "Detection failed."
    assert body["request_id"] == response.headers["x-request-id"]
    errors = [r for r in logs if r.levelno >= logging.ERROR]
    assert errors and errors[0].request_id == body["request_id"]


def test_unexpected_error_returns_500_with_request_id_and_cors(client, tmp_path, monkeypatch):
    from test_api import _make_mp4

    def broken(*args, **kwargs):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(main.cv2, "VideoCapture", broken)
    clip = _make_mp4(tmp_path / "clip.mp4")
    response = client.post(
        "/api/detect/video",
        files={"file": ("clip.mp4", clip, "video/mp4")},
        headers={"Origin": "http://localhost:5173"},
    )
    assert response.status_code == 500
    assert response.json() == {
        "detail": "Internal server error.",
        "request_id": response.headers["x-request-id"],
    }
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_video_encode_failure_is_clear_and_logged_without_paths(client, tmp_path, monkeypatch, logs):
    from test_api import _make_mp4

    monkeypatch.setattr(main.imageio_ffmpeg, "get_ffmpeg_exe", lambda: "false")
    clip = _make_mp4(tmp_path / "clip.mp4")
    response = client.post(
        "/api/detect/video",
        files={"file": ("clip.mp4", clip, "video/mp4")},
    )
    assert response.status_code == 500
    assert response.json()["detail"] == "Could not encode output video."
    formatter = JsonFormatter()
    encode_logs = [r for r in logs if r.getMessage() == "video_encode_failed"]
    assert encode_logs
    assert "/tmp" not in formatter.format(encode_logs[0])


def test_temp_cleanup_failure_is_logged_not_raised(monkeypatch, logs):
    def fail(*args, **kwargs):
        raise OSError("disk busy")

    monkeypatch.setattr(main.shutil, "rmtree", fail)
    main.cleanup_temp_dir("/tmp/whatever")  # must not raise
    warnings = [r for r in logs if r.getMessage() == "temp_cleanup_failed"]
    assert warnings and warnings[0].levelno == logging.WARNING


# --- readiness ------------------------------------------------------------

def test_ready_when_model_loaded(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "model": main.MODEL_NAME}


def test_model_missing_gives_503_but_health_stays_up(client, bus_jpg_bytes, monkeypatch):
    monkeypatch.setattr(main, "model", None)
    assert client.get("/health").status_code == 200
    ready = client.get("/ready")
    assert ready.status_code == 503
    assert ready.json()["status"] == "not_ready"
    detect = client.post(
        "/api/detect/image",
        files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    assert detect.status_code == 503
    assert "model" in detect.json()["detail"].lower()


def test_missing_model_file_does_not_crash_startup():
    code = (
        "from fastapi.testclient import TestClient;"
        "import main;"
        "print(main.model is None, TestClient(main.app).get('/ready').status_code)"
    )
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", ""),
           "MODEL_NAME": "does-not-exist.onnx"}
    out = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True,
        cwd=os.path.dirname(main.__file__), check=True,
    )
    assert out.stdout.split()[-2:] == ["True", "503"]
    assert "model_load_failed" in out.stdout + out.stderr


# --- metrics --------------------------------------------------------------

def test_metrics_counts_requests_and_errors(client, bus_jpg_bytes):
    before = client.get("/api/metrics").json()
    client.post("/api/detect/image", files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")})
    client.post("/api/detect/image", files={"file": ("x.txt", b"x", "text/plain")})
    after = client.get("/api/metrics").json()
    assert after["requests_total"] == before["requests_total"] + 2
    assert after["client_errors_total"] == before["client_errors_total"] + 1
    assert after["server_errors_total"] == before["server_errors_total"]
    assert 0 <= after["error_rate"] <= 1
    assert set(after["latency_ms"]) == {"avg", "p95", "max"}
    assert after["memory_rss_mb"] > 0
    assert after["uptime_seconds"] >= 0
    assert after["model_loaded"] is True


def test_metrics_ignore_health_checks(client):
    before = client.get("/api/metrics").json()["requests_total"]
    client.get("/health")
    client.get("/ready")
    client.get("/api/metrics")
    assert client.get("/api/metrics").json()["requests_total"] == before


def test_non_api_paths_with_no_route_are_not_counted_as_errors(client):
    # Incident 2026-12-17: browsers ask for /favicon.ico and Render probes "/",
    # which made error_rate 0.8 with no real user errors.
    before = client.get("/api/metrics").json()
    client.get("/favicon.ico")
    client.get("/")
    client.head("/")
    after = client.get("/api/metrics").json()
    assert after["requests_total"] == before["requests_total"]
    assert after["client_errors_total"] == before["client_errors_total"]
    assert after["unmatched_requests_total"] == before["unmatched_requests_total"] + 3


def test_unknown_api_path_still_counts_as_client_error(client):
    # A wrong /api/ path is a real bug (for example the frontend calls a bad URL).
    before = client.get("/api/metrics").json()
    assert client.get("/api/detect/nope").status_code == 404
    after = client.get("/api/metrics").json()
    assert after["requests_total"] == before["requests_total"] + 1
    assert after["client_errors_total"] == before["client_errors_total"] + 1


def test_non_api_unmatched_request_is_logged_at_info(client, logs):
    client.get("/favicon.ico")
    (record,) = _access(logs, "/favicon.ico")
    assert record.levelno == logging.INFO
    assert record.status == 404


def test_access_log_level_follows_status(client, logs):
    client.post("/api/detect/image", files={"file": ("x.txt", b"x", "text/plain")})
    (record,) = _access(logs, "/api/detect/image")
    assert record.levelno == logging.WARNING
