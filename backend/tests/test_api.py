import base64
import os

import cv2
import numpy as np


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


def test_detect_image_accepts_webp(client, bus_jpg_bytes):
    # The upload box advertises WEBP, so the API must accept it.
    img = cv2.imdecode(np.frombuffer(bus_jpg_bytes, np.uint8), cv2.IMREAD_COLOR)
    ok, webp = cv2.imencode(".webp", img)
    assert ok
    response = client.post(
        "/api/detect/image",
        files={"file": ("bus.webp", webp.tobytes(), "image/webp")},
    )
    assert response.status_code == 200
    assert response.json()["total_detections"] > 0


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
    assert out == ["yolov8n.onnx", "0.25", str(20 * 1024 * 1024)]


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


def _make_mp4(path, frames=10, fps=10):
    import cv2
    from pathlib import Path

    ASSETS = Path(__file__).parent / "assets"

    img = cv2.resize(cv2.imread(str(ASSETS / "bus.jpg")), (320, 240))
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (320, 240)
    )
    for _ in range(frames):
        writer.write(img)
    writer.release()
    return path.read_bytes()


def _video_codec(path):
    import subprocess

    import imageio_ffmpeg

    probe = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(path)],
        capture_output=True,
        text=True,
    )
    return probe.stderr


def test_detect_video_returns_browser_playable_h264(client, tmp_path):
    clip = _make_mp4(tmp_path / "clip.mp4")
    response = client.post(
        "/api/detect/video",
        files={"file": ("clip.mp4", clip, "video/mp4")},
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["x-processed-frames"] == "10"
    out = tmp_path / "out.mp4"
    out.write_bytes(response.content)
    info = _video_codec(out)
    assert "Video: h264" in info
    assert "yuv420p" in info


def test_video_settings_defaults():
    import subprocess
    import sys

    code = "import main; print(main.MAX_VIDEO_SECONDS, main.VIDEO_FRAME_STEP)"
    clean_env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "")}
    out = subprocess.run(
        [sys.executable, "-c", code],
        env=clean_env, capture_output=True, text=True, check=True,
    ).stdout.split()[-2:]
    assert out == ["10", "1"]


def test_detect_video_rejects_longer_than_max_seconds(client, tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main, "MAX_VIDEO_SECONDS", 1)
    clip = _make_mp4(tmp_path / "long.mp4", frames=20, fps=10)
    response = client.post(
        "/api/detect/video",
        files={"file": ("long.mp4", clip, "video/mp4")},
    )
    assert response.status_code == 400
    assert "1 seconds" in response.json()["detail"]


def test_detect_video_frame_step_skips_frames(client, tmp_path, monkeypatch):
    import main

    monkeypatch.setattr(main, "VIDEO_FRAME_STEP", 3)
    clip = _make_mp4(tmp_path / "clip.mp4", frames=10, fps=10)
    response = client.post(
        "/api/detect/video",
        files={"file": ("clip.mp4", clip, "video/mp4")},
    )
    assert response.status_code == 200
    assert response.headers["x-processed-frames"] == "4"
    out = tmp_path / "out.mp4"
    out.write_bytes(response.content)
    assert "Video: h264" in _video_codec(out)


def test_limits_endpoint_reports_current_settings(client, monkeypatch):
    import main

    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
    monkeypatch.setattr(main, "MAX_VIDEO_SECONDS", 5)
    response = client.get("/api/limits")
    assert response.status_code == 200
    assert response.json() == {
        "max_upload_mb": 10,
        "max_video_seconds": 5,
        "max_video_width": 1280,
        "max_video_height": 720,
    }
