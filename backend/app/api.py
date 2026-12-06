import hashlib
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .device_types import classify_device
from .notifications import compute_transitions, dispatch_alert
from .report import build_site_report_pdf
from .anomaly import is_unusual_arrival
from .scoring import continuity_score
from .sla import monthly_sla
from .models import Agent, Device, HealthMeasurement, NotificationChannel, PresenceEvent, Site, User
from .schemas import (
    AgentCreate,
    AgentResponse,
    DashboardDevice,
    DashboardSite,
    DeviceUpdate,
    HealthMeasurementResponse,
    LoginIn,
    NotificationChannelCreate,
    NotificationChannelResponse,
    SiteCreate,
    SiteResponse,
    SiteUpdate,
    SnapshotIn,
    PresenceEventResponse,
    SnapshotResponse,
    TokenResponse,
    UserCreate,
    UserResponse,
)
from .security import hash_password, issue_token, read_token, verify_password

router = APIRouter(prefix="/api/v1")


def now() -> datetime:
    return datetime.now(timezone.utc)


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"code": "UNAUTHENTICATED", "message": "Sesión requerida"})
    claims = read_token(authorization.removeprefix("Bearer "))
    user = db.get(User, claims["sub"]) if claims else None
    if user is None:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHENTICATED", "message": "Sesión inválida o expirada"})
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "Se requiere rol administrador"})
    return user


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginIn, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail={"code": "INVALID_CREDENTIALS", "message": "Correo o contraseña incorrectos"})
    token = issue_token(user_id=user.id, role=user.role, ttl_seconds=get_settings().session_ttl_seconds)
    return TokenResponse(access_token=token, role=user.role)


@router.post("/auth/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> User:
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail={"code": "EMAIL_TAKEN", "message": "Ya existe un usuario con ese correo"})
    user = User(email=email, password_hash=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/notification-channels", response_model=NotificationChannelResponse, status_code=status.HTTP_201_CREATED)
def create_channel(payload: NotificationChannelCreate, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> NotificationChannel:
    channel = NotificationChannel(kind=payload.kind, name=payload.name, target=payload.target)
    db.add(channel)
    db.commit()
    db.refresh(channel)
    return NotificationChannelResponse.from_channel(channel)


@router.get("/notification-channels", response_model=list[NotificationChannelResponse])
def list_channels(_: User = Depends(current_user), db: Session = Depends(get_db)) -> list[NotificationChannelResponse]:
    return [NotificationChannelResponse.from_channel(channel) for channel in db.scalars(select(NotificationChannel).order_by(NotificationChannel.name))]


@router.get("/sites/{site_id}/report.pdf")
def site_report(site_id: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> Response:
    site = db.get(Site, site_id)
    if site is None:
        raise HTTPException(status_code=404, detail={"code": "SITE_NOT_FOUND", "message": "Site not found"})
    dashboard_site = next(item for item in dashboard(_, db) if item.id == site_id)
    present = [(device.mac_address, device.ip_address, device.device_type) for device in dashboard_site.devices if device.is_present]
    pdf = build_site_report_pdf(
        site_name=site.name,
        location=site.location,
        status=dashboard_site.status,
        internet_status=dashboard_site.internet_status,
        latency_ms=dashboard_site.latency_ms,
        download_mbps=dashboard_site.download_mbps,
        availability_percent=dashboard_site.availability_percent,
        present_devices=present,
    )
    filename = f"informe-{site.name.lower().replace(' ', '-')}.pdf"
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/auth/me", response_model=UserResponse)
def me(user: User = Depends(current_user)) -> User:
    return user


@router.post("/sites", response_model=SiteResponse, status_code=status.HTTP_201_CREATED)
def create_site(payload: SiteCreate, db: Session = Depends(get_db)) -> Site:
    site = Site(name=payload.name, location=payload.location)
    db.add(site)
    db.commit()
    db.refresh(site)
    return site


@router.get("/sites", response_model=list[SiteResponse])
def list_sites(_: User = Depends(current_user), db: Session = Depends(get_db)) -> list[Site]:
    return list(db.scalars(select(Site).order_by(Site.name)))


def _get_site_or_404(db: Session, site_id: str) -> Site:
    site = db.get(Site, site_id)
    if site is None:
        raise HTTPException(status_code=404, detail={"code": "SITE_NOT_FOUND", "message": "Site not found"})
    return site


AGENT_FILE = Path(__file__).resolve().parents[2] / "agent" / "main.py"


def _agent_source() -> bytes:
    return AGENT_FILE.read_bytes()


def _agent_version() -> str:
    for line in _agent_source().decode("utf-8").splitlines():
        if line.startswith("AGENT_VERSION"):
            return line.split("=", 1)[1].strip().strip('"')
    raise HTTPException(status_code=500, detail={"code": "AGENT_VERSION_MISSING", "message": "Agent version not declared"})


@router.get("/agent/release")
def agent_release() -> dict:
    payload = _agent_source()
    return {
        "version": _agent_version(),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "url": "/api/v1/agent/download",
    }


@router.get("/agent/download")
def agent_download() -> Response:
    return Response(content=_agent_source(), media_type="text/x-python", headers={"Content-Disposition": 'attachment; filename="main.py"'})


@router.get("/sites/{site_id}/sla")
def site_sla(site_id: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    _get_site_or_404(db, site_id)
    measurements = [
        {"measured_at": measurement.measured_at, "internet_reachable": measurement.internet_reachable}
        for measurement in db.scalars(select(HealthMeasurement).where(HealthMeasurement.site_id == site_id))
    ]
    return monthly_sla(measurements, get_settings().sla_target_percent)


@router.get("/sites/{site_id}", response_model=SiteResponse)
def get_site(site_id: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> Site:
    return _get_site_or_404(db, site_id)


@router.patch("/sites/{site_id}", response_model=SiteResponse)
def update_site(site_id: str, payload: SiteUpdate, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> Site:
    site = _get_site_or_404(db, site_id)
    if payload.name is not None:
        site.name = payload.name
    if payload.location is not None:
        site.location = payload.location
    db.commit()
    db.refresh(site)
    return site


@router.delete("/sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_site(site_id: str, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    site = _get_site_or_404(db, site_id)
    db.delete(site)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/agents", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
def create_agent(payload: AgentCreate, db: Session = Depends(get_db)) -> Agent:
    if db.get(Site, payload.site_id) is None:
        raise HTTPException(status_code=404, detail={"code": "SITE_NOT_FOUND", "message": "Site not found"})
    agent = Agent(site_id=payload.site_id, name=payload.name, token=payload.token)
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


@router.patch("/sites/{site_id}/devices/{mac_address}", response_model=DashboardDevice)
def update_device(site_id: str, mac_address: str, payload: DeviceUpdate, db: Session = Depends(get_db)) -> Device:
    normalized_mac = mac_address.replace("-", ":").lower()
    device = db.scalar(select(Device).where(Device.site_id == site_id, Device.mac_address == normalized_mac))
    if device is None:
        raise HTTPException(status_code=404, detail={"code": "DEVICE_NOT_FOUND", "message": "Device not found"})
    if payload.category is not None:
        device.category = payload.category
    if payload.hostname is not None:
        device.hostname = payload.hostname
    db.commit()
    db.refresh(device)
    return device


@router.post("/agents/{agent_id}/snapshots", response_model=SnapshotResponse)
def ingest_snapshot(
    agent_id: str,
    payload: SnapshotIn,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> SnapshotResponse:
    agent = db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail={"code": "AGENT_NOT_FOUND", "message": "Agent not found"})
    if authorization != f"Bearer {agent.token}":
        raise HTTPException(status_code=401, detail={"code": "INVALID_AGENT_TOKEN", "message": "Invalid agent token"})

    captured_at = payload.captured_at
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=timezone.utc)
    devices = payload.unique_devices()
    existing = {device.mac_address: device for device in db.scalars(select(Device).where(Device.site_id == agent.site_id))}
    incoming = {item.mac_address for item in devices}
    for device in existing.values():
        if device.is_present and device.mac_address not in incoming:
            db.add(PresenceEvent(site_id=agent.site_id, mac_address=device.mac_address, event_type="disconnected", occurred_at=captured_at))
        device.is_present = False
    for item in devices:
        device = existing.get(item.mac_address)
        if device is None:
            device = Device(site_id=agent.site_id, mac_address=item.mac_address)
            db.add(device)
            db.add(PresenceEvent(site_id=agent.site_id, mac_address=item.mac_address, event_type="connected", occurred_at=captured_at))
        elif not device.is_present:
            db.add(PresenceEvent(site_id=agent.site_id, mac_address=item.mac_address, event_type="connected", occurred_at=captured_at))
        classification = classify_device(item.mac_address, item.ip_address, item.hostname)
        device.ip_address = item.ip_address
        device.hostname = item.hostname
        device.manufacturer = item.manufacturer or classification.manufacturer
        device.device_type = classification.device_type
        device.randomized_mac = classification.randomized_mac
        if item.category != "unknown" or device.category is None:
            device.category = item.category
        device.is_present = True
        device.last_seen_at = captured_at
    site = db.get(Site, agent.site_id)
    previous = _site_alert_state(db, site)
    site.last_seen_at = captured_at
    site.internet_reachable = payload.internet_reachable
    site.latency_ms = payload.latency_ms
    if payload.download_mbps is not None:
        site.download_mbps = payload.download_mbps
    if payload.internet_reachable is not None:
        db.add(HealthMeasurement(site_id=agent.site_id, internet_reachable=payload.internet_reachable, latency_ms=payload.latency_ms, measured_at=captured_at))
    db.commit()
    current = _site_alert_state(db, site)
    for transition, alert in compute_transitions(previous, current):
        dispatch_alert(db, site.name, transition, alert)
    return SnapshotResponse(received_devices=len(devices), processed_at=now())


def _site_alert_state(db: Session, site: Site) -> dict:
    devices = list(db.scalars(select(Device).where(Device.site_id == site.id)))
    alerts = []
    if any(device.category == "unknown" and device.is_present for device in devices):
        alerts.append("unknown_devices")
    if any(device.category == "critical" and device.is_present for device in devices):
        alerts.append("critical_device")
    if site.internet_reachable is False:
        alerts.append("internet_down")
    if _has_unusual_arrival(db, site, devices):
        alerts.append("unusual_arrival")
    return {"alerts": alerts}


def _has_unusual_arrival(db: Session, site: Site, devices: list[Device]) -> bool:
    history = [event.occurred_at for event in db.scalars(select(PresenceEvent).where(PresenceEvent.site_id == site.id, PresenceEvent.event_type == "connected"))]
    for device in devices:
        if not device.is_present:
            continue
        first_seen = db.scalar(
            select(PresenceEvent.occurred_at)
            .where(PresenceEvent.site_id == site.id, PresenceEvent.mac_address == device.mac_address, PresenceEvent.event_type == "connected")
            .order_by(PresenceEvent.occurred_at)
            .limit(1)
        )
        if first_seen is None:
            continue
        if first_seen.tzinfo is None:
            first_seen = first_seen.replace(tzinfo=timezone.utc)
        if is_unusual_arrival([h if h.tzinfo else h.replace(tzinfo=timezone.utc) for h in history], first_seen):
            return True
    return False





@router.get("/sites/{site_id}/presence", response_model=list[PresenceEventResponse])
def presence(site_id: str, db: Session = Depends(get_db)) -> list[PresenceEvent]:
    if db.get(Site, site_id) is None:
        raise HTTPException(status_code=404, detail={"code": "SITE_NOT_FOUND", "message": "Site not found"})
    return list(db.scalars(select(PresenceEvent).where(PresenceEvent.site_id == site_id).order_by(PresenceEvent.occurred_at.desc()).limit(50)))


@router.get("/dashboard", response_model=list[DashboardSite])
def dashboard(_: User = Depends(current_user), db: Session = Depends(get_db)) -> list[DashboardSite]:
    settings = get_settings()
    current = now()
    result = []
    for site in db.scalars(select(Site).order_by(Site.name)):
        devices = list(site.devices)
        last_seen = site.last_seen_at
        if last_seen and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        age = (current - last_seen).total_seconds() if last_seen else None
        if age is None or age > settings.telemetry_stale_seconds:
            site_status = "offline"
        elif site.internet_reachable is False or (site.latency_ms is not None and site.latency_ms > settings.degraded_latency_ms):
            site_status = "degraded"
        else:
            site_status = "online"
        present = [device for device in devices if device.is_present]
        measurements = list(db.scalars(select(HealthMeasurement).where(HealthMeasurement.site_id == site.id).order_by(HealthMeasurement.measured_at.desc()).limit(12)))
        result.append(
            DashboardSite(
                id=site.id,
                name=site.name,
                location=site.location,
                status=site_status,
                device_count=len(devices),
                present_device_count=len(present),
                    unknown_device_count=sum(device.category == "unknown" and device.is_present for device in devices),
                    last_seen_at=site.last_seen_at,
                    internet_status=("healthy" if site.internet_reachable is True else "down" if site.internet_reachable is False else "unknown"),
                    latency_ms=site.latency_ms,
                    download_mbps=site.download_mbps,
                    continuity_score=continuity_score(
                        availability_percent=round(sum(measurement.internet_reachable for measurement in measurements) / max(1, len(measurements)) * 100, 1),
                        latency_ms=site.latency_ms,
                        download_mbps=site.download_mbps,
                        incidents=sum(measurement.internet_reachable is False for measurement in measurements),
                    ),
                    alerts=_site_alert_state(db, site)["alerts"],
                    recent_events=[PresenceEventResponse.model_validate(event) for event in db.scalars(select(PresenceEvent).where(PresenceEvent.site_id == site.id).order_by(PresenceEvent.occurred_at.desc()).limit(5))],
                    health_history=[HealthMeasurementResponse.model_validate(measurement) for measurement in measurements],
                    availability_percent=round(sum(measurement.internet_reachable for measurement in measurements) / max(1, len(measurements)) * 100, 1),
                    average_latency_ms=(round(sum(measurement.latency_ms for measurement in measurements if measurement.latency_ms is not None) / len([measurement for measurement in measurements if measurement.latency_ms is not None]), 1) if any(measurement.latency_ms is not None for measurement in measurements) else None),
                    devices=[DashboardDevice.model_validate(device) for device in devices],
            )
        )
    return result
