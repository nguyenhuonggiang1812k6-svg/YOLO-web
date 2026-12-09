import pytest
from fastapi.testclient import TestClient
from pathlib import Path

import main

ASSETS = Path(__file__).parent / "assets"


@pytest.fixture(scope="session")
def client():
    return TestClient(main.app)


@pytest.fixture(scope="session")
def bus_jpg_bytes():
    return (ASSETS / "bus.jpg").read_bytes()
