from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


def test_presence_history_records_connect_and_disconnect(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Historial"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Agente", "token": token}, headers=session_headers).json()
        url = f"/api/v1/agents/{agent['id']}/snapshots"
        headers = {"Authorization": f"Bearer {token}"}
        client.post(url, headers=headers, json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:FF"}]})
        client.post(url, headers=headers, json={"devices": []})

        response = client.get(f"/api/v1/sites/{site['id']}/presence", headers=session_headers)

        assert response.status_code == 200
        assert [event["event_type"] for event in response.json()] == ["disconnected", "connected"]
