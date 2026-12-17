"""Week 7 use case: count people and vehicles in images and short videos."""
import json

import cv2
import pytest

from test_api import _make_mp4

TARGET = ["person", "bicycle", "car", "motorcycle", "bus", "truck"]


@pytest.fixture(scope="module")
def small_bus_jpg(bus_jpg_bytes):
    # At 320x240 the model also sees a "dog": a class outside this use case.
    import numpy as np

    img = cv2.imdecode(np.frombuffer(bus_jpg_bytes, np.uint8), cv2.IMREAD_COLOR)
    ok, buf = cv2.imencode(".jpg", cv2.resize(img, (320, 240)))
    assert ok
    return buf.tobytes()


def _post_image(client, data, **params):
    return client.post(
        "/api/detect/image",
        files={"file": ("bus.jpg", data, "image/jpeg")},
        params=params,
    )


# --- image ----------------------------------------------------------------

def test_image_counts_people_and_vehicles_by_default(client, bus_jpg_bytes):
    body = _post_image(client, bus_jpg_bytes).json()
    assert body["classes"] == TARGET
    assert body["counts"] == {
        "person": 4, "bicycle": 0, "car": 0, "motorcycle": 0, "bus": 1, "truck": 0,
    }
    assert body["total_detections"] == 5


def test_image_ignores_classes_outside_the_use_case(client, small_bus_jpg):
    body = _post_image(client, small_bus_jpg).json()
    names = {d["class_name"] for d in body["detections"]}
    assert "dog" not in names
    assert names <= set(TARGET)
    assert body["total_detections"] == sum(body["counts"].values())


def test_image_class_filter_keeps_only_selected(client, bus_jpg_bytes):
    body = _post_image(client, bus_jpg_bytes, classes="bus").json()
    assert body["classes"] == ["bus"]
    assert body["counts"] == {"bus": 1}
    assert [d["class_name"] for d in body["detections"]] == ["bus"]


def test_class_filter_ignores_case_spaces_and_order(client, bus_jpg_bytes):
    body = _post_image(client, bus_jpg_bytes, classes=" Bus , PERSON,bus").json()
    assert body["classes"] == ["person", "bus"]
    assert body["counts"] == {"person": 4, "bus": 1}


def test_unknown_class_returns_clear_400(client, bus_jpg_bytes):
    response = _post_image(client, bus_jpg_bytes, classes="person,dog")
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "dog" in detail
    assert "person, bicycle, car, motorcycle, bus, truck" in detail


@pytest.mark.parametrize("raw", ["", " , "])
def test_empty_class_list_returns_400(client, bus_jpg_bytes, raw):
    response = _post_image(client, bus_jpg_bytes, classes=raw)
    assert response.status_code == 400
    assert "at least one" in response.json()["detail"]


# --- video ----------------------------------------------------------------

def _post_video(client, clip, **params):
    return client.post(
        "/api/detect/video",
        files={"file": ("clip.mp4", clip, "video/mp4")},
        params=params,
        headers={"Origin": "http://localhost:5173"},
    )


def test_video_summary_counts_peak_and_average_per_frame(client, tmp_path):
    response = _post_video(client, _make_mp4(tmp_path / "clip.mp4"))
    assert response.status_code == 200
    summary = json.loads(response.headers["x-detection-summary"])
    assert summary["classes"] == TARGET
    assert summary["frames"] == 10
    assert set(summary["max_per_frame"]) == set(TARGET)
    assert set(summary["avg_per_frame"]) == set(TARGET)
    # Every frame is the same bus photo: people and the bus are in it.
    assert summary["max_per_frame"]["person"] >= 3
    assert summary["max_per_frame"]["bus"] == 1
    for name in TARGET:
        assert summary["avg_per_frame"][name] <= summary["max_per_frame"][name]
    total = sum(summary["avg_per_frame"].values()) * summary["frames"]
    assert int(response.headers["x-total-detections"]) == pytest.approx(total, abs=1)


def test_video_summary_header_is_readable_by_the_browser(client, tmp_path):
    response = _post_video(client, _make_mp4(tmp_path / "clip.mp4", frames=2))
    exposed = response.headers["access-control-expose-headers"]
    assert "X-Detection-Summary" in exposed


def test_video_class_filter(client, tmp_path):
    response = _post_video(client, _make_mp4(tmp_path / "clip.mp4", frames=3), classes="bus")
    summary = json.loads(response.headers["x-detection-summary"])
    assert summary["classes"] == ["bus"]
    assert summary["max_per_frame"] == {"bus": 1}
    assert int(response.headers["x-total-detections"]) == 3


def test_video_unknown_class_returns_400(client, tmp_path):
    response = _post_video(client, _make_mp4(tmp_path / "clip.mp4", frames=2), classes="cat")
    assert response.status_code == 400
    assert "cat" in response.json()["detail"]
