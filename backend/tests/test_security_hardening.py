from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.crypto import decrypt, encrypt
from app.db import SessionLocal
from app.main import app
from app.models import AlertEvent, HealthMeasurement, LoginFailure, PresenceEvent
from app.security import is_blocked, record_failure
from app.watchdog import purge_expired


def _site_with_agent(client, headers):
    site = client.post("/api/v1/sites", json={"name": f"Sede seguridad {uuid4()}"}, headers=headers).json()
    token = f"token-{uuid4()}"
    agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=headers).json()
    return site, agent, token


def test_encrypt_roundtrip_is_not_plaintext():
    cipher = encrypt("secreto-123")
    assert cipher != "secreto-123"
    assert decrypt(cipher) == "secreto-123"
    assert encrypt("secreto-123") != cipher


def test_agent_token_and_channel_target_are_encrypted_at_rest(session_headers):
    with TestClient(app) as client:
        _, agent, token = _site_with_agent(client, session_headers)
        channel = client.post("/api/v1/notification-channels", json={"kind": "webhook", "name": f"C {uuid4()}", "target": "https://example.com/hook-secreto"}, headers=session_headers).json()
        with SessionLocal() as db:
            raw_token = db.execute(text("SELECT token FROM agents WHERE id = :id"), {"id": agent["id"]}).scalar_one()
            raw_target = db.execute(text("SELECT target FROM notification_channels WHERE id = :id"), {"id": channel["id"]}).scalar_one()
        assert token not in raw_token
        assert "hook-secreto" not in raw_target
        assert decrypt(raw_token) == token
        response = client.post(f"/api/v1/agents/{agent['id']}/snapshots", json={"devices": []}, headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 200


def test_stream_ticket_is_single_use_and_token_in_url_is_rejected(session_headers):
    with TestClient(app) as client:
        assert client.post("/api/v1/stream/ticket").status_code == 401
        ticket = client.post("/api/v1/stream/ticket", headers=session_headers).json()
        assert ticket["expires_in"] == 30
        from app.api import consume_stream_ticket

        assert consume_stream_ticket(ticket["ticket"]) is not None
        assert consume_stream_ticket(ticket["ticket"]) is None
        assert client.get("/api/v1/stream", params={"ticket": ticket["ticket"]}).status_code == 401
        session_token = session_headers["Authorization"].removeprefix("Bearer ")
        assert client.get("/api/v1/stream", params={"token": session_token}).status_code == 422


def test_stream_ticket_expires():
    from app import api

    api._stream_tickets["vencido"] = ("user", 0.0)
    assert api.consume_stream_ticket("vencido") is None


def test_purge_removes_only_expired_rows(session_headers):
    with TestClient(app) as client:
        site, _, _ = _site_with_agent(client, session_headers)
    old = datetime.now(timezone.utc) - timedelta(days=100)
    recent = datetime.now(timezone.utc) - timedelta(days=5)
    with SessionLocal() as db:
        for moment in (old, recent):
            db.add(HealthMeasurement(site_id=site["id"], internet_reachable=True, measured_at=moment))
            db.add(PresenceEvent(site_id=site["id"], mac_address="aa:bb:cc:dd:ee:01", event_type="connected", occurred_at=moment))
            db.add(AlertEvent(site_id=site["id"], site_name="x", transition="raised", alert="internet_down", occurred_at=moment))
        db.commit()
        purge_expired(db, retention_days=90)
        for model, column in ((HealthMeasurement, HealthMeasurement.measured_at), (PresenceEvent, PresenceEvent.occurred_at), (AlertEvent, AlertEvent.occurred_at)):
            remaining = list(db.scalars(select(column).where(model.site_id == site["id"])))
            assert len(remaining) == 1


def test_device_export_and_erase_by_mac(session_headers):
    mac = "AA:BB:CC:00:11:22"
    with TestClient(app) as client:
        site, agent, token = _site_with_agent(client, session_headers)
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", json={"devices": [{"mac_address": mac, "hostname": "laptop-ana"}]}, headers={"Authorization": f"Bearer {token}"})
        exported = client.get(f"/api/v1/devices/{mac}/export", headers=session_headers)
        assert exported.status_code == 200
        body = exported.json()
        assert body["mac_address"] == mac.lower()
        assert body["devices"][0]["hostname"] == "laptop-ana"
        assert body["presence_events"]
        erased = client.delete(f"/api/v1/devices/{mac}", headers=session_headers)
        assert erased.status_code == 200
        assert erased.json()["devices_deleted"] == 1
        assert client.get(f"/api/v1/devices/{mac}/export", headers=session_headers).status_code == 404
        audit = client.get("/api/v1/audit-events", headers=session_headers).json()
        assert any(event["action"] == "device.erase" and "aa:bb:cc" in event["summary"] and "00:11:22" not in event["summary"] for event in audit)
        assert client.get("/api/v1/devices/no-es-mac/export", headers=session_headers).status_code == 422


def test_device_endpoints_require_admin(session_headers):
    with TestClient(app) as client:
        email = f"viewer-{uuid4()}@test.local"
        client.post("/api/v1/auth/users", json={"email": email, "password": "clave-segura-123", "role": "viewer"}, headers=session_headers)
        viewer = client.post("/api/v1/auth/login", json={"email": email, "password": "clave-segura-123"}).json()
        headers = {"Authorization": f"Bearer {viewer['access_token']}"}
        assert client.get("/api/v1/devices/AA:BB:CC:00:11:22/export", headers=headers).status_code == 403
        assert client.delete("/api/v1/devices/AA:BB:CC:00:11:22", headers=headers).status_code == 403


def test_password_change_rotates_sessions(session_headers):
    with TestClient(app) as client:
        email = f"cambio-{uuid4()}@test.local"
        client.post("/api/v1/auth/users", json={"email": email, "password": "clave-original-1", "role": "viewer"}, headers=session_headers)
        old = client.post("/api/v1/auth/login", json={"email": email, "password": "clave-original-1"}).json()["access_token"]
        old_headers = {"Authorization": f"Bearer {old}"}
        wrong = client.post("/api/v1/auth/password", json={"current_password": "no-es-esta-1", "new_password": "clave-nueva-123"}, headers=old_headers)
        assert wrong.status_code == 401
        short = client.post("/api/v1/auth/password", json={"current_password": "clave-original-1", "new_password": "corta"}, headers=old_headers)
        assert short.status_code == 422
        changed = client.post("/api/v1/auth/password", json={"current_password": "clave-original-1", "new_password": "clave-nueva-123"}, headers=old_headers)
        assert changed.status_code == 200
        new_headers = {"Authorization": f"Bearer {changed.json()['access_token']}"}
        assert client.get("/api/v1/auth/me", headers=new_headers).status_code == 200
        assert client.get("/api/v1/auth/me", headers=old_headers).status_code == 401
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "clave-original-1"}).status_code == 401
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "clave-nueva-123"}).status_code == 200


def test_rate_limit_is_persisted_and_expires():
    key = f"persistido-{uuid4()}"
    with SessionLocal() as db:
        for _ in range(5):
            record_failure(db, key)
        assert is_blocked(db, key)
        db.execute(LoginFailure.__table__.update().where(LoginFailure.key == key).values(occurred_at=datetime.now(timezone.utc) - timedelta(hours=1)))
        db.commit()
        assert not is_blocked(db, key)


def test_presence_history_requires_session(session_headers):
    with TestClient(app) as client:
        site, _, _ = _site_with_agent(client, session_headers)
        assert client.get(f"/api/v1/sites/{site['id']}/presence").status_code == 401
        assert client.get(f"/api/v1/sites/{site['id']}/presence", headers=session_headers).status_code == 200


def test_report_filename_survives_non_latin_site_names(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede 🚀 {uuid4()}"}, headers=session_headers).json()
        assert client.get(f"/api/v1/sites/{site['id']}/report.pdf", headers=session_headers).status_code == 200
        assert client.get(f"/api/v1/sites/{site['id']}/evidence.pdf", headers=session_headers).status_code == 200
