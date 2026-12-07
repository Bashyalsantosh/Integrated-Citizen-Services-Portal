from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_live_returns_ok():
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_available():
    response = client.get("/api/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/health/live" in response.json()["paths"]
