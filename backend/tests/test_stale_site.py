from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Site


def test_site_without_recent_telemetry_is_offline(session_headers):
    with TestClient(app) as client:
        site = client.post("/api/v1/sites", json={"name": "Sede Sin Senal"}, headers=session_headers).json()
        token = f"token-{uuid4()}"
        agent = client.post("/api/v1/agents", json={"site_id": site["id"], "name": "Gateway", "token": token}, headers=session_headers).json()
        client.post(
            f"/api/v1/agents/{agent['id']}/snapshots",
            headers={"Authorization": f"Bearer {token}"},
            json={"devices": [], "internet_reachable": True, "latency_ms": 20},
        )
        with SessionLocal() as session:
            db_site = session.get(Site, site["id"])
            db_site.last_seen_at = datetime.now(timezone.utc) - timedelta(hours=1)
            session.commit()

        dashboard = client.get("/api/v1/dashboard", headers=session_headers).json()
        current_site = next(item for item in dashboard if item["id"] == site["id"])

        assert current_site["status"] == "offline"
