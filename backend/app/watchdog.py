import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal
from .models import Site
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


async def run_watchdog(interval_seconds: int = 30) -> None:
    while True:
        with SessionLocal() as db:
            check_offline_sites(db)
        await asyncio.sleep(interval_seconds)
