from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_site_snapshot_and_dashboard(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Central", "location": "Lima"}, headers=session_headers)
        assert site.status_code == 201
        site_id = site.json()["id"]
        token = f"local-agent-token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site_id, "name": "Gateway", "token": token}, headers=session_headers)
        assert agent.status_code == 201
        snapshot = client.post(
            f"/api/v1/agents/{agent.json()['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:FF", "ip_address": "192.168.1.10"}], "internet_reachable": True, "latency_ms": 18.5},
        )
        assert snapshot.status_code == 200
        dashboard = client.get("/api/v1/dashboard", headers=session_headers)
        current_site = next(item for item in dashboard.json() if item["id"] == site_id)
        assert current_site["status"] == "online"
        assert current_site["internet_status"] == "healthy"
        assert current_site["latency_ms"] == 18.5
        assert current_site["devices"][0]["is_present"] is True


def test_unknown_agent_is_rejected(session_headers):
    with TestClient(app) as client:
        response = client.post("/api/v1/agents/missing/snapshots", json={"devices": []})
        assert response.status_code == 404


def test_snapshot_requires_agent_token(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Segura"}, headers=session_headers).json()
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Gateway", "token": f"token-{uuid4()}"}, headers=session_headers).json()
        response = client.post(f"/api/v1/agents/{agent['id']}/snapshots", json={"devices": []})
        assert response.status_code == 401


def test_agent_creation_returns_token_for_initial_setup(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Nueva"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente local", "token": token}, headers=session_headers)
        assert agent.status_code == 201
        assert agent.json()["token"] == token


def test_snapshot_accepts_agent_iso_timestamp(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede ISO"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente local", "token": token}, headers=session_headers).json()
        response = client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"captured_at": "2026-12-04T23:18:30.662279+00:00", "devices": []},
        )
        assert response.status_code == 200
