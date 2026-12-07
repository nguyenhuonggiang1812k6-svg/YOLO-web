import base64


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
