from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_timestamps_are_serialized_with_utc_offset(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede TZ {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}, headers=session_headers).json()
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:10"}], "internet_reachable": True},
        )
        current = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])

        assert current["last_seen_at"].endswith(("Z", "+00:00"))
        assert current["recent_events"][0]["occurred_at"].endswith(("Z", "+00:00"))


def test_cors_preflight_allows_patch_for_device_updates(session_headers):
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/sites/any/devices/AA:BB:CC:DD:EE:10",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "PATCH"},
        )
        assert "PATCH" in response.headers.get("access-control-allow-methods", "")


def test_cors_preflight_allows_delete_for_site_removal(session_headers):
    with TestClient(app) as client:
        response = client.options(
            "/api/v1/sites/any",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "DELETE"},
        )
        assert "DELETE" in response.headers.get("access-control-allow-methods", "")
