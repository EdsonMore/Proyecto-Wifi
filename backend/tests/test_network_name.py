from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_snapshot_network_name_is_shown_in_dashboard(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede SSID {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        headers = {"Authorization": f"Bearer {token}"}
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", json={"devices": [], "network_name": "Oficina 5G"}, headers=headers)
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", json={"devices": []}, headers=headers)
        current = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])
        assert current["network_name"] == "Oficina 5G"


def test_snapshot_rejects_oversized_network_name(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede SSID {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        response = client.post(f"/api/v1/agents/{agent['id']}/snapshots", json={"devices": [], "network_name": "x" * 65}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 422
