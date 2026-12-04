from fastapi.testclient import TestClient

from briefklar.api.main import app
from briefklar.config import APP_NAME

client = TestClient(app)


def test_health_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "app": APP_NAME}
