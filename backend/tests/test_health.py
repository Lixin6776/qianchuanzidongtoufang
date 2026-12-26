import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_health_contract() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_cors_allows_local_frontend(client):
    response = client.options(
        "/api/chat",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("PUT", "/api/local-config"),
        ("PATCH", "/api/ops-tasks/none"),
        ("DELETE", "/api/knowledge-base/files/none"),
    ],
)
def test_cors_allows_mutating_methods_used_by_local_frontend(client, method, path):
    response = client.options(
        path,
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert method in response.headers["access-control-allow-methods"]
