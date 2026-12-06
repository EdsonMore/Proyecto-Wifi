from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_dashboard_exposes_unknown_device_alert(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Alertas"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}, headers=session_headers).json()
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:FF"}], "internet_reachable": False},
        )
        dashboard = client.get("/api/v1/dashboard", headers=session_headers).json()
        current_site = next(item for item in dashboard if item["id"] == site["id"])
        assert current_site["alerts"] == ["unknown_devices", "internet_down"]
