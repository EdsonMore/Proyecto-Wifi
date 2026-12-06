from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_dashboard_reports_recent_internet_health(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede SLA"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}, headers=session_headers).json()
        url = f"/api/v1/agents/{agent['id']}/snapshots"
        headers = {"Authorization": f"Bearer {token}"}
        client.post(url, headers=headers, json={"internet_reachable": True, "latency_ms": 20, "devices": []})
        client.post(url, headers=headers, json={"internet_reachable": False, "latency_ms": None, "devices": []})

        site_data = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])

        assert site_data["availability_percent"] == 50.0
        assert site_data["average_latency_ms"] == 20.0
