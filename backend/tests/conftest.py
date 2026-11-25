import os

import pytest
from fastapi.testclient import TestClient

# Keep tests away from any development database before app modules import settings.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://triage:triage@localhost:5432/triagedesk_test"
)


@pytest.fixture()
def client() -> TestClient:
    from app.main import app

    return TestClient(app)
