from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import notifications
from app.db import SessionLocal
from app.main import app
from app.models import AlertEvent, HealthMeasurement, Site
from app.security import LoginThrottle


def _create_viewer(client: TestClient, session_headers: dict, password: str = "clave-segura-123") -> tuple[str, dict]:
    email = f"viewer-{uuid4()}@test.local"
    created = client.post("/api/v1/auth/users", json={"email": email, "password": password, "role": "viewer"}, headers=session_headers)
    assert created.status_code == 201
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    return created.json()["id"], {"Authorization": f"Bearer {login.json()['access_token']}"}


def _create_site(client: TestClient, session_headers: dict, name: str | None = None) -> dict:
    return client.post("/api/v1/sites", json={"name": name or f"Sede {uuid4()}"}, headers=session_headers).json()


def test_audit_log_records_site_lifecycle_with_actor(session_headers):
    with TestClient(app) as client:
        site = _create_site(client, session_headers, f"Sede Auditoria {uuid4()}")
        client.patch(f"/api/v1/sites/{site['id']}", json={"location": "Cusco"}, headers=session_headers)
        client.delete(f"/api/v1/sites/{site['id']}", headers=session_headers)

        events = client.get("/api/v1/audit-events", headers=session_headers).json()
        mine = [event for event in events if event["entity_id"] == site["id"]]
        assert [event["action"] for event in reversed(mine)][-3:] == ["site.create", "site.update", "site.delete"]
        assert all(event["actor_email"] == "admin@test.local" for event in mine)
        assert all(event["occurred_at"].endswith(("Z", "+00:00")) for event in mine)


def test_audit_log_is_admin_only(session_headers):
    with TestClient(app) as client:
        _, viewer = _create_viewer(client, session_headers)
        assert client.get("/api/v1/audit-events", headers=viewer).status_code == 403


def test_admin_can_deactivate_user_and_they_lose_access(session_headers):
    with TestClient(app) as client:
        email = f"baja-{uuid4()}@test.local"
        user_id = client.post("/api/v1/auth/users", json={"email": email, "password": "clave-segura-123", "role": "viewer"}, headers=session_headers).json()["id"]
        viewer = {"Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': email, 'password': 'clave-segura-123'}).json()['access_token']}"}
        assert client.get("/api/v1/dashboard", headers=viewer).status_code == 200

        response = client.patch(f"/api/v1/users/{user_id}", json={"is_active": False}, headers=session_headers)
        assert response.status_code == 200
        assert response.json()["is_active"] is False
        assert client.get("/api/v1/dashboard", headers=viewer).status_code == 401
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "clave-segura-123"}).status_code == 401


def test_admin_can_change_role(session_headers):
    with TestClient(app) as client:
        user_id, _ = _create_viewer(client, session_headers)
        response = client.patch(f"/api/v1/users/{user_id}", json={"role": "admin"}, headers=session_headers)
        assert response.status_code == 200
        assert response.json()["role"] == "admin"


def test_admin_cannot_lock_out_themselves(session_headers):
    with TestClient(app) as client:
        me = client.get("/api/v1/auth/me", headers=session_headers).json()
        assert client.patch(f"/api/v1/users/{me['id']}", json={"is_active": False}, headers=session_headers).status_code == 409
        assert client.patch(f"/api/v1/users/{me['id']}", json={"role": "viewer"}, headers=session_headers).status_code == 409


def test_users_listing_is_admin_only(session_headers):
    with TestClient(app) as client:
        _, viewer = _create_viewer(client, session_headers)
        assert client.get("/api/v1/users", headers=viewer).status_code == 403
        assert any(item["email"] == "admin@test.local" for item in client.get("/api/v1/users", headers=session_headers).json())


def test_login_is_blocked_after_repeated_failures(session_headers):
    with TestClient(app) as client:
        email = f"brute-{uuid4()}@test.local"
        client.post("/api/v1/auth/users", json={"email": email, "password": "clave-segura-123", "role": "viewer"}, headers=session_headers)
        statuses = [client.post("/api/v1/auth/login", json={"email": email, "password": "mala-clave-000"}).status_code for _ in range(6)]
        assert statuses[:5] == [401] * 5
        assert statuses[5] == 429
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "clave-segura-123"}).status_code == 429


def test_login_throttle_window_expires():
    throttle = LoginThrottle(max_failures=2, window_seconds=60)
    throttle.record_failure("k")
    throttle.record_failure("k")
    assert throttle.is_blocked("k")
    throttle._failures["k"].clear()
    assert not throttle.is_blocked("k")


def test_acknowledging_alert_is_reflected_in_dashboard_and_audited(session_headers):
    with TestClient(app) as client:
        site = _create_site(client, session_headers)
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", headers={"Authorization": f"Bearer {token}"}, json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:20"}], "internet_reachable": False})

        ack = client.post(f"/api/v1/sites/{site['id']}/alerts/internet_down/ack", headers=session_headers)
        assert ack.status_code == 200
        current = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])
        assert "internet_down" in current["alerts"]
        assert current["acknowledged_alerts"] == ["internet_down"]
        assert any(event["action"] == "alert.acknowledge" and event["entity_id"] == site["id"] for event in client.get("/api/v1/audit-events", headers=session_headers).json())

        assert client.delete(f"/api/v1/sites/{site['id']}/alerts/internet_down/ack", headers=session_headers).status_code == 204
        current = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])
        assert current["acknowledged_alerts"] == []


def test_unknown_alert_cannot_be_acknowledged(session_headers):
    with TestClient(app) as client:
        site = _create_site(client, session_headers)
        assert client.post(f"/api/v1/sites/{site['id']}/alerts/inventado/ack", headers=session_headers).status_code == 404


def test_alert_transitions_are_persisted_for_history(session_headers, monkeypatch):
    monkeypatch.setattr(notifications, "send_webhook", lambda url, text, client=None: None)
    with SessionLocal() as db:
        db.execute(delete(AlertEvent))
        db.commit()
    with TestClient(app) as client:
        client.post("/api/v1/notification-channels", json={"kind": "webhook", "name": "H", "target": "https://example.com/h"}, headers=session_headers)
        site = _create_site(client, session_headers, f"Sede Historial Alertas {uuid4()}")
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", headers={"Authorization": f"Bearer {token}"}, json={"devices": [], "internet_reachable": False})

        events = client.get(f"/api/v1/alerts?site_id={site['id']}", headers=session_headers).json()
        assert any(event["alert"] == "internet_down" and event["transition"] == "raised" for event in events)

        csv_response = client.get("/api/v1/alerts/export.csv", headers=session_headers)
        assert csv_response.status_code == 200
        assert "internet_down" in csv_response.text
        assert csv_response.headers["content-type"].startswith("text/csv")


def test_history_buckets_hourly_and_six_hourly(session_headers):
    with TestClient(app) as client:
        site = _create_site(client, session_headers)
        base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        with SessionLocal() as db:
            db.add(HealthMeasurement(site_id=site["id"], internet_reachable=True, latency_ms=20, measured_at=base - timedelta(minutes=10)))
            db.add(HealthMeasurement(site_id=site["id"], internet_reachable=False, latency_ms=None, measured_at=base - timedelta(minutes=5)))
            db.add(HealthMeasurement(site_id=site["id"], internet_reachable=True, latency_ms=40, measured_at=base - timedelta(days=3)))
            db.commit()

        daily = client.get(f"/api/v1/sites/{site['id']}/history?range=24h", headers=session_headers).json()
        assert len(daily) == 1
        assert daily[0]["samples"] == 2
        assert daily[0]["availability_percent"] == 50.0
        assert daily[0]["average_latency_ms"] == 20.0

        weekly = client.get(f"/api/v1/sites/{site['id']}/history?range=7d", headers=session_headers).json()
        assert sum(point["samples"] for point in weekly) == 3


def test_history_rejects_unknown_range(session_headers):
    with TestClient(app) as client:
        site = _create_site(client, session_headers)
        assert client.get(f"/api/v1/sites/{site['id']}/history?range=1y", headers=session_headers).status_code == 422


def test_sites_export_csv_lists_sites_with_utf8_bom(session_headers):
    with TestClient(app) as client:
        name = f"Sede CSV {uuid4()}"
        _create_site(client, session_headers, name)
        response = client.get("/api/v1/sites/export.csv", headers=session_headers)
        assert response.status_code == 200
        assert response.text.startswith("\ufeff")
        assert name in response.text
        assert response.headers["content-disposition"].startswith("attachment; filename=")


def test_site_devices_export_csv(session_headers):
    with TestClient(app) as client:
        site = _create_site(client, session_headers)
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", headers={"Authorization": f"Bearer {token}"}, json={"devices": [{"mac_address": "AA:BB:CC:DD:EE:30", "hostname": "pc-1"}]})
        response = client.get(f"/api/v1/sites/{site['id']}/export.csv", headers=session_headers)
        assert response.status_code == 200
        assert "aa:bb:cc:dd:ee:30" in response.text
        assert "pc-1" in response.text


def test_sites_and_agents_creation_requires_admin(session_headers):
    with TestClient(app) as client:
        assert client.post("/api/v1/sites", json={"name": "Anonima"}).status_code == 401
        _, viewer = _create_viewer(client, session_headers)
        assert client.post("/api/v1/sites", json={"name": "Viewer"}, headers=viewer).status_code == 403
