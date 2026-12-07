from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.realtime import broadcaster


def test_hostname_is_kept_when_a_later_snapshot_has_none(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede Nombres {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        mac = "AA:BB:CC:DD:EE:40"
        headers = {"Authorization": f"Bearer {token}"}
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", headers=headers, json={"devices": [{"mac_address": mac, "hostname": "laptop-ventas"}]})
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", headers=headers, json={"devices": [{"mac_address": mac}]})

        current = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])
        device = next(item for item in current["devices"] if item["mac_address"] == mac.lower())
        assert device["hostname"] == "laptop-ventas"


def test_stream_requires_a_valid_session():
    with TestClient(app) as client:
        assert client.get("/api/v1/stream?ticket=no-valido").status_code == 401


def test_broadcaster_notifies_subscribers_and_unsubscribes():
    subscription = broadcaster.subscribe()
    broadcaster.publish()
    assert not subscription.empty()
    broadcaster.drain(subscription)
    assert subscription.empty()
    broadcaster.unsubscribe(subscription)
    broadcaster.publish()
    assert subscription.empty()


def test_commit_publishes_a_change_event(session_headers):
    subscription = broadcaster.subscribe()
    try:
        with TestClient(app) as client:
            client.post("/api/v1/sites", json={"name": f"Sede Evento {uuid4()}"}, headers=session_headers)
        assert not subscription.empty()
    finally:
        broadcaster.unsubscribe(subscription)
