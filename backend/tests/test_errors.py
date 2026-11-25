import pytest
from app.errors import ApiError, install_error_handlers
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel


class Payload(BaseModel):
    name: str


@pytest.fixture()
def error_app() -> FastAPI:
    app = FastAPI()
    install_error_handlers(app)

    @app.get("/api-error")
    def raise_api_error() -> None:
        raise ApiError(409, "conflict", "Already exists", details=[{"field": "name"}])

    @app.get("/http-error")
    def raise_http_error() -> None:
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="Not allowed")

    @app.post("/validated")
    def validated(payload: Payload) -> Payload:
        return payload

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("kaboom")

    return app


def test_api_error_envelope(error_app: FastAPI) -> None:
    response = TestClient(error_app).get("/api-error")

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "conflict",
            "message": "Already exists",
            "details": [{"field": "name"}],
        }
    }


def test_http_exception_is_wrapped(error_app: FastAPI) -> None:
    response = TestClient(error_app).get("/http-error")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"
    assert response.json()["error"]["message"] == "Not allowed"


def test_validation_error_is_wrapped(error_app: FastAPI) -> None:
    response = TestClient(error_app).post("/validated", json={})

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert body["details"][0]["loc"] == ["body", "name"]


def test_unhandled_error_does_not_leak_details(error_app: FastAPI) -> None:
    client = TestClient(error_app, raise_server_exceptions=False)

    response = client.get("/boom")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Internal server error", "details": []}
    }
    assert "kaboom" not in response.text
