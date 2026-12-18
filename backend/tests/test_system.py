from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["version"]
    assert resp.headers["X-Request-ID"]


def test_health_under_api_prefix(client: TestClient) -> None:
    assert client.get("/api/v1/health").status_code == 200


def test_request_id_is_echoed(client: TestClient) -> None:
    resp = client.get("/health", headers={"X-Request-ID": "trace-b0-001"})
    assert resp.headers["X-Request-ID"] == "trace-b0-001"


def test_ready_reports_database_state(client: TestClient) -> None:
    resp = client.get("/health/ready")
    assert resp.status_code in (200, 503)
    body = resp.json()
    assert body["status"] in {"ready", "unavailable"}
    assert body["database"] in {"up", "down"}
