import os

os.environ["DATABASE_URL"] = "sqlite:///./test_wifi_continuity.db"
os.environ["ADMIN_EMAIL"] = "admin@test.local"
os.environ["ADMIN_PASSWORD"] = "admin-test-password-123"

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def session_headers():
    with TestClient(app) as client:
        login = client.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": "admin-test-password-123"})
        return {"Authorization": f"Bearer {login.json()['access_token']}"}
