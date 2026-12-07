import asyncio
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal
from .models import AlertEvent, HealthMeasurement, PresenceEvent, Site
from .notifications import dispatch_alert


def _is_stale(site: Site, current: datetime, threshold: int) -> bool:
    last_seen = site.last_seen_at
    if last_seen is None:
        return True
    if last_seen.tzinfo is None:
        last_seen = last_seen.replace(tzinfo=timezone.utc)
    return (current - last_seen).total_seconds() > threshold


def check_offline_sites(db: Session) -> None:
    threshold = get_settings().telemetry_stale_seconds
    current = datetime.now(timezone.utc)
    for site in db.scalars(select(Site)):
        silent = _is_stale(site, current, threshold)
        if silent and not site.is_silent:
            site.is_silent = True
            dispatch_alert(db, site.name, "raised", "site_offline", site.id)
        elif not silent and site.is_silent:
            site.is_silent = False
            dispatch_alert(db, site.name, "resolved", "site_offline", site.id)
    db.commit()


PURGE_EVERY_SECONDS = 86400


def purge_expired(db: Session, retention_days: int) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    db.execute(delete(PresenceEvent).where(PresenceEvent.occurred_at < cutoff))
    db.execute(delete(HealthMeasurement).where(HealthMeasurement.measured_at < cutoff))
    db.execute(delete(AlertEvent).where(AlertEvent.occurred_at < cutoff))
    db.commit()


async def run_watchdog(interval_seconds: int = 30) -> None:
    last_purge = None
    while True:
        with SessionLocal() as db:
            check_offline_sites(db)
            if last_purge is None or time.monotonic() - last_purge >= PURGE_EVERY_SECONDS:
                purge_expired(db, get_settings().retention_days)
                last_purge = time.monotonic()
        await asyncio.sleep(interval_seconds)
