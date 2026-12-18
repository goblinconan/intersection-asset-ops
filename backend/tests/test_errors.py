from fastapi.testclient import TestClient

from app.main import create_app


def test_unknown_path_uses_unified_error_shape(client: TestClient) -> None:
    resp = client.get("/api/v1/not-exists")
    assert resp.status_code == 404
    error = resp.json()["error"]
    assert error["code"] == "NOT_FOUND"
    assert error["request_id"] == resp.headers["X-Request-ID"]


def test_validation_error_uses_unified_error_shape() -> None:
    app = create_app()

    @app.get("/_test/echo")
    def echo(page: int) -> dict[str, int]:
        return {"page": page}

    with TestClient(app) as test_client:
        resp = test_client.get("/_test/echo", params={"page": "abc"})

    assert resp.status_code == 422
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]
