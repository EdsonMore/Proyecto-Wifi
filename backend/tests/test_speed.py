from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.speed import mbps_from_bytes


def test_mbps_conversion():
    assert mbps_from_bytes(1_250_000, 1.0) == 10.0


def test_zero_duration_is_safe():
    assert mbps_from_bytes(1_000, 0) == 0.0


def test_snapshot_stores_download_speed_and_dashboard_exposes_it(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede Velocidad {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [], "internet_reachable": True, "latency_ms": 20, "download_mbps": 85.4},
        )
        current = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])
        assert current["download_mbps"] == 85.4


def test_download_speed_rejects_negative_values(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede Vel Neg {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        response = client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [], "download_mbps": -5},
        )
        assert response.status_code == 422
