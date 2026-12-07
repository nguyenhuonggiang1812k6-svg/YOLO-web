import base64
import os


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_detect_image_valid(client, bus_jpg_bytes):
    response = client.post(
        "/api/detect/image",
        files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total_detections"] > 0
    assert body["total_detections"] == len(body["detections"])
    assert body["processing_time_seconds"] >= 0
    for det in body["detections"]:
        assert isinstance(det["class_name"], str)
        assert 0 <= det["confidence"] <= 1
        assert set(det["box"]) == {"xmin", "ymin", "xmax", "ymax"}
    assert any(d["class_name"] == "person" for d in body["detections"])
    annotated = base64.b64decode(body["annotated_image_base64"])
    assert annotated[:2] == b"\xff\xd8"


def test_detect_image_rejects_text_file(client):
    response = client.post(
        "/api/detect/image",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert response.status_code == 400


def test_detect_image_corrupt_returns_400(client):
    response = client.post(
        "/api/detect/image",
        files={"file": ("broken.jpg", b"not an image", "image/jpeg")},
    )
    assert response.status_code == 400


def test_detect_image_empty_returns_400(client):
    response = client.post(
        "/api/detect/image",
        files={"file": ("empty.jpg", b"", "image/jpeg")},
    )
    assert response.status_code == 400


def test_detect_image_bad_confidence_returns_400(client, bus_jpg_bytes):
    response = client.post(
        "/api/detect/image?confidence=1.5",
        files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    assert response.status_code == 400


def test_settings_defaults():
    # Run in a clean subprocess so exported env vars cannot affect the result.
    import subprocess
    import sys

    code = (
        "import main;"
        "print(main.MODEL_NAME, main.CONFIDENCE_DEFAULT, main.MAX_UPLOAD_BYTES)"
    )
    clean_env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "")}
    out = subprocess.run(
        [sys.executable, "-c", code],
        env=clean_env, capture_output=True, text=True, check=True,
    ).stdout.split()[-3:]
    assert out == ["yolov8n.pt", "0.25", str(20 * 1024 * 1024)]


def test_detect_image_too_large_returns_413(client, bus_jpg_bytes, monkeypatch):
    import main

    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 1000)
    response = client.post(
        "/api/detect/image",
        files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    assert response.status_code == 413


def test_detect_image_uses_default_confidence(client, bus_jpg_bytes, monkeypatch):
    import main

    monkeypatch.setattr(main, "CONFIDENCE_DEFAULT", 0.99)
    response = client.post(
        "/api/detect/image",
        files={"file": ("bus.jpg", bus_jpg_bytes, "image/jpeg")},
    )
    assert response.status_code == 200
    assert all(d["confidence"] >= 0.99 for d in response.json()["detections"])


def _preflight(client, origin):
    return client.options(
        "/api/detect/image",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
        },
    )


def test_cors_allows_frontend_origin(client):
    response = _preflight(client, "http://localhost:5173")
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_blocks_other_origin(client):
    response = _preflight(client, "http://evil.example")
    assert "access-control-allow-origin" not in response.headers
