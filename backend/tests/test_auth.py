from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.security import hash_password, issue_token, read_token, verify_password


def test_password_hash_verifies_and_rejects_wrong_password():
    stored = hash_password("clave-segura-123")
    assert verify_password("clave-segura-123", stored)
    assert not verify_password("otra", stored)
    assert "clave-segura-123" not in stored


def test_token_roundtrip_and_tamper_detection():
    token = issue_token(user_id="u1", role="admin", ttl_seconds=60)
    claims = read_token(token)
    assert claims["sub"] == "u1" and claims["role"] == "admin"
    assert read_token(token[:-2] + "xx") is None


def test_dashboard_requires_session():
    with TestClient(app) as client:
        assert client.get("/api/v1/dashboard").status_code == 401


def test_admin_creates_viewer_who_can_log_in_and_read_dashboard(session_headers):
    with TestClient(app) as client:
        email = f"user-{uuid4()}@test.local"
        created = client.post("/api/v1/auth/users", json={"email": email, "password": "clave-segura-123", "role": "viewer"}, headers=session_headers)
        assert created.status_code == 201
        login = client.post("/api/v1/auth/login", json={"email": email, "password": "clave-segura-123"})
        assert login.status_code == 200
        token = login.json()["access_token"]
        assert client.get("/api/v1/dashboard", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_viewer_cannot_create_users(session_headers):
    with TestClient(app) as client:
        email = f"viewer-{uuid4()}@test.local"
        client.post("/api/v1/auth/users", json={"email": email, "password": "clave-segura-123", "role": "viewer"}, headers=session_headers)
        login = client.post("/api/v1/auth/login", json={"email": email, "password": "clave-segura-123"})
        viewer = {"Authorization": f"Bearer {login.json()['access_token']}"}
        response = client.post("/api/v1/auth/users", json={"email": f"x-{uuid4()}@test.local", "password": "clave-segura-123"}, headers=viewer)
        assert response.status_code == 403


def test_wrong_password_is_rejected():
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/login", json={"email": "nadie@test.local", "password": "nope-nope-nope"})
        assert response.status_code == 401
