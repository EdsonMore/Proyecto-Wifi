from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import notifications
from app.db import SessionLocal
from app.main import app
from app.models import NotificationChannel, Site
from app.watchdog import check_offline_sites


def test_watchdog_notifies_once_when_site_goes_silent(session_headers, monkeypatch):
    with SessionLocal() as db:
        db.execute(delete(NotificationChannel))
        db.commit()

    sent: list[str] = []
    monkeypatch.setattr(notifications, "send_webhook", lambda url, text, client=None: sent.append(text))
    with TestClient(app) as client:
        client.post("/api/v1/notification-channels", json={"kind": "webhook", "name": "W", "target": "https://example.com/h"}, headers=session_headers)
        site = client.post("/api/v1/sites", json={"name": f"Sede Silencio {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        client.post(f"/api/v1/agents/{agent['id']}/snapshots", headers={"Authorization": f"Bearer {token}"}, json={"devices": []})

    with SessionLocal() as db:
        db_site = db.get(Site, site["id"])
        db_site.last_seen_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()

    sent.clear()
    with SessionLocal() as db:
        check_offline_sites(db)
    with SessionLocal() as db:
        check_offline_sites(db)

    offline_messages = [text for text in sent if site["name"] in text]
    assert len(offline_messages) == 1
