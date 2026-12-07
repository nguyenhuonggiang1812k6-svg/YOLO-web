import pytest
from fastapi.testclient import TestClient
from ultralytics.utils import ASSETS

import main


@pytest.fixture(scope="session")
def client():
    return TestClient(main.app)


@pytest.fixture(scope="session")
def bus_jpg_bytes():
    return (ASSETS / "bus.jpg").read_bytes()
