from fastapi.testclient import TestClient


def test_oversized_request_returns_json_413_before_validation(client: TestClient) -> None:
    response = client.post(
        "/api/v1/tickets",
        content=b"{" + b"x" * 1_048_576,
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413
    body = response.json()
    assert body["error"]["code"] == "payload_too_large"
    assert "1048576" in body["error"]["message"]


def test_api_sets_conservative_security_headers(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"


def test_cors_only_echoes_configured_origins(client: TestClient) -> None:
    allowed = client.get("/healthz", headers={"Origin": "http://localhost:8080"})
    denied = client.get("/healthz", headers={"Origin": "http://evil.test"})

    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:8080"
    assert denied.headers.get("access-control-allow-origin") is None
