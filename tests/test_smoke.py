from fastapi.testclient import TestClient

import api


def test_package_imports():
    import nfl_spi, nfl_spi.sources  # noqa: F401


def test_health():
    assert TestClient(api.app).get("/api/health").json() == {"status": "ok"}
