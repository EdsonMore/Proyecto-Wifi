from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def _site_with_snapshot(client: TestClient, headers: dict, payload: dict) -> dict:
    site = client.post("/api/v1/sites", json={"name": f"Sede {uuid4()}"}, headers=headers).json()
    token = f"token-{uuid4()}"
    agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}, headers=headers).json()
    client.post(f"/api/v1/agents/{agent['id']}/snapshots", headers={"Authorization": f"Bearer {token}"}, json=payload)
    dashboard = client.get("/api/v1/dashboard", headers=headers).json()
    return next(item for item in dashboard if item["id"] == site["id"])


def test_site_with_internet_down_is_degraded(session_headers):
    with TestClient(app) as client:
        current = _site_with_snapshot(client, session_headers, {"devices": [], "internet_reachable": False})
        assert current["status"] == "degraded"


def test_site_with_high_latency_is_degraded(session_headers):
    with TestClient(app) as client:
        current = _site_with_snapshot(client, session_headers, {"devices": [], "internet_reachable": True, "latency_ms": 900})
        assert current["status"] == "degraded"


def test_healthy_site_stays_online(session_headers):
    with TestClient(app) as client:
        current = _site_with_snapshot(client, session_headers, {"devices": [], "internet_reachable": True, "latency_ms": 25})
        assert current["status"] == "online"
