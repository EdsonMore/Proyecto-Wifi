from uuid import uuid4

from fastapi.testclient import TestClient

from app import notifications
from app.main import app


def test_channel_crud_requires_admin(session_headers):
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/notification-channels",
            json={"kind": "webhook", "name": "Ops", "target": "https://example.com/hook"},
            headers=session_headers,
        )
        assert response.status_code == 201
        assert "target" not in response.json()
        assert "https://example.com/hook" not in response.text
        listing = client.get("/api/v1/notification-channels", headers=session_headers)
        assert listing.status_code == 200
        assert any(item["name"] == "Ops" for item in listing.json())
        assert "https://example.com/hook" not in listing.text


def test_state_change_dispatches_to_enabled_channels(session_headers, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(notifications, "send_webhook", lambda url, text, client=None: sent.append(text))
    with TestClient(app) as client:
        client.post(
            "/api/v1/notification-channels",
            json={"kind": "webhook", "name": "Ops", "target": "https://example.com/hook"},
            headers=session_headers,
        )
        site = client.post("/api/v1/sites", json={"name": f"Sede Notif {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [], "internet_reachable": False},
        )
        assert any("Internet sin conexión" in text and site["name"] in text for text in sent)
