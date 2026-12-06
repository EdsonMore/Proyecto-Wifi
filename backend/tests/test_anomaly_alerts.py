from datetime import datetime, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.db import SessionLocal
from app.main import app
from app.models import PresenceEvent


def test_new_device_at_unusual_hour_raises_alert(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": f"Sede Anomalia {uuid4()}"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "A", "token": token}, headers=session_headers).json()
        with SessionLocal() as db:
            for _ in range(60):
                db.add(PresenceEvent(site_id=site["id"], mac_address="aa:aa:aa:aa:aa:01", event_type="connected", occurred_at=datetime(2026, 11, 10, 9, tzinfo=timezone.utc)))
            for _ in range(40):
                db.add(PresenceEvent(site_id=site["id"], mac_address="aa:aa:aa:aa:aa:02", event_type="connected", occurred_at=datetime(2026, 11, 10, 10, tzinfo=timezone.utc)))
            db.commit()

        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"captured_at": "2026-12-05T03:10:00+00:00", "devices": [{"mac_address": "AA:BB:CC:DD:EE:99"}]},
        )
        current = next(item for item in client.get("/api/v1/dashboard", headers=session_headers).json() if item["id"] == site["id"])
        assert "unusual_arrival" in current["alerts"]
