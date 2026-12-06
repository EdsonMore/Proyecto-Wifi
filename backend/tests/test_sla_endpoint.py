from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_sla_endpoint_requires_session_and_returns_months(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede SLA {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [], "internet_reachable": True},
        )
        assert client.get(f"/api/v1/sites/{site['id']}/sla").status_code == 401
        response = client.get(f"/api/v1/sites/{site['id']}/sla", headers=session_headers)
        assert response.status_code == 200
        months = response.json()
        assert months and months[0]["target_percent"] == 99.5
        assert months[0]["samples"] >= 1


def test_sla_endpoint_unknown_site_returns_404(session_headers):
    with TestClient(app) as client:
        assert client.get("/api/v1/sites/no-existe/sla", headers=session_headers).status_code == 404
