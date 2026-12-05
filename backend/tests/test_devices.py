from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_device_category_can_be_updated():
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Inventario"}).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}).json()
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:FF"}]},
        )
        response = client.patch(
            f"/api/v1/sites/{site['id']}/devices/aa:bb:cc:dd:ee:ff",
            json={"category": "authorized", "hostname": "Laptop Carlos"},
        )
        assert response.status_code == 200
        assert response.json()["category"] == "authorized"
        assert response.json()["hostname"] == "Laptop Carlos"
