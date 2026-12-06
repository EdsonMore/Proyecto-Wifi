from fastapi.testclient import TestClient

from app.main import app


def test_agent_release_endpoint_exposes_version_and_sha256(session_headers):
    with TestClient(app) as client:
        response = client.get("/api/v1/agent/release")
        assert response.status_code == 200
        body = response.json()
        assert body["version"]
        assert len(body["sha256"]) == 64
        assert body["url"].endswith("/api/v1/agent/download")


def test_agent_download_matches_published_hash():
    import hashlib

    with TestClient(app) as client:
        release = client.get("/api/v1/agent/release").json()
        payload = client.get("/api/v1/agent/download").content
        assert hashlib.sha256(payload).hexdigest() == release["sha256"]
