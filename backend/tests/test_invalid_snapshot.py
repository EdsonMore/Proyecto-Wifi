from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_invalid_snapshot_returns_422_and_keeps_inventory(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Validacion"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}, headers=session_headers).json()
        headers = {"Authorization": f"Bearer {token}"}
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers=headers,
            json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:02"}]},
        )

        response = client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers=headers,
            json={"devices": [{"mac_address": "no-es-mac"}]},
        )

        assert response.status_code == 422
        current_site = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])
        assert current_site["device_count"] == 1
        assert current_site["devices"][0]["mac_address"] == "aa:bb:cc:dd:ee:02"
        assert current_site["devices"][0]["is_present"] is True
