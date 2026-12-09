from collections import Counter
from pathlib import Path

import cv2
import pytest

from detector import Detector

ASSETS = Path(__file__).parent / "assets"
MODEL = Path(__file__).parent.parent / "yolov8n.onnx"


@pytest.fixture(scope="module")
def detector():
    return Detector(str(MODEL))


@pytest.fixture(scope="module")
def bus_img():
    return cv2.imread(str(ASSETS / "bus.jpg"))


def test_detects_people_and_bus(detector, bus_img):
    dets = detector.detect(bus_img, conf=0.25)
    counts = Counter(d.class_name for d in dets)
    assert counts["person"] == 4
    assert counts["bus"] == 1


def test_boxes_are_inside_image(detector, bus_img):
    h, w = bus_img.shape[:2]
    for d in detector.detect(bus_img, conf=0.25):
        x1, y1, x2, y2 = d.box
        assert 0 <= x1 < x2 <= w
        assert 0 <= y1 < y2 <= h
        assert 0.25 <= d.confidence <= 1


def test_bus_box_covers_the_bus(detector, bus_img):
    bus = next(d for d in detector.detect(bus_img, conf=0.25) if d.class_name == "bus")
    x1, y1, x2, y2 = bus.box
    # The bus spans most of the 810x1080 photo width, upper-middle area.
    assert x2 - x1 > 600
    assert 150 < y1 < 300 and 600 < y2 < 850


def test_higher_confidence_returns_fewer(detector, bus_img):
    assert len(detector.detect(bus_img, conf=0.8)) < len(detector.detect(bus_img, conf=0.25))


def test_annotate_draws_on_a_copy(detector, bus_img):
    dets = detector.detect(bus_img, conf=0.25)
    out = detector.annotate(bus_img, dets)
    assert out.shape == bus_img.shape
    assert (out != bus_img).any()
    assert out is not bus_img


def test_class_names_come_from_model(detector):
    assert detector.names[0] == "person"
    assert len(detector.names) == 80
