import csv
import hashlib
import hmac
import secrets
import threading
import unicodedata
import io
import json
import queue
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal, get_db
from .realtime import broadcaster
from .device_types import classify_device
from .notifications import compute_transitions, dispatch_alert
from .evidence import summarize_evidence
from .report import build_breach_report_pdf, build_site_report_pdf
from .anomaly import is_unusual_arrival
from .scoring import continuity_score
from .sla import monthly_sla
from .models import Agent, AlertAcknowledgement, AlertEvent, AuditEvent, Device, HealthMeasurement, Network, NotificationChannel, Outage, PresenceEvent, Site, SpeedTest, User
from .schemas import (
    AgentCreate,
    AgentResponse,
    AlertAckResponse,
    AlertEventResponse,
    AuditEventResponse,
    HistoryPoint,
    UserUpdate,
    DashboardDevice,
    DashboardSite,
    DeviceUpdate,
    HealthMeasurementResponse,
    LoginIn,
    PasswordChange,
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
from .schemas import PLAN_FIELDS, as_utc, normalize_mac
from .security import hash_password, is_blocked, issue_token, read_token, record_failure, reset_failures, verify_password

router = APIRouter(prefix="/api/v1")
STREAM_HEARTBEAT_SECONDS = 5.0
STREAM_DEBOUNCE_SECONDS = 0.15
STREAM_TICKET_SECONDS = 30
_stream_tickets: dict[str, tuple[str, float]] = {}
_stream_tickets_lock = threading.Lock()
ALERT_KEYS = {"unknown_devices", "critical_device", "internet_down", "unusual_arrival"}
HISTORY_SPANS = {"24h": (timedelta(hours=24), 60), "7d": (timedelta(days=7), 360)}


def now() -> datetime:
    return datetime.now(timezone.utc)


def current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"code": "UNAUTHENTICATED", "message": "Sesión requerida"})
    user = _user_from_token(db, authorization.removeprefix("Bearer "))
    if user is None:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHENTICATED", "message": "Sesión inválida o expirada"})
    return user


def _user_from_token(db: Session, token: str) -> User | None:
    claims = read_token(token)
    user = db.get(User, claims["sub"]) if claims else None
    if user is None or not user.is_active:
        return None
    if user.password_changed_at is not None and claims.get("iat", 0) < as_utc(user.password_changed_at).timestamp():
        return None
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "Se requiere rol administrador"})
    return user


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenResponse:
    throttle_key = f"{client_host(request)}|{payload.email.lower()}"
    if is_blocked(db, throttle_key):
        raise HTTPException(status_code=429, detail={"code": "TOO_MANY_ATTEMPTS", "message": "Demasiados intentos. Espera 15 minutos e inténtalo de nuevo"})
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        record_failure(db, throttle_key)
        raise HTTPException(status_code=401, detail={"code": "INVALID_CREDENTIALS", "message": "Correo o contraseña incorrectos"})
    reset_failures(db, throttle_key)
    token = issue_token(user_id=user.id, role=user.role, ttl_seconds=get_settings().session_ttl_seconds)
    return TokenResponse(access_token=token, role=user.role)


@router.post("/auth/password", response_model=TokenResponse)
def change_password(payload: PasswordChange, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> TokenResponse:
    throttle_key = f"{client_host(request)}|password|{user.id}"
    if is_blocked(db, throttle_key):
        raise HTTPException(status_code=429, detail={"code": "TOO_MANY_ATTEMPTS", "message": "Demasiados intentos. Espera 15 minutos e inténtalo de nuevo"})
    if not verify_password(payload.current_password, user.password_hash):
        record_failure(db, throttle_key)
        raise HTTPException(status_code=401, detail={"code": "INVALID_CREDENTIALS", "message": "La contraseña actual no es correcta"})
    reset_failures(db, throttle_key)
    user.password_hash = hash_password(payload.new_password)
    user.password_changed_at = now()
    audit(db, user, "user.password", "user", user.id, f"{user.email} cambió su contraseña")
    db.commit()
    token = issue_token(user_id=user.id, role=user.role, ttl_seconds=get_settings().session_ttl_seconds)
    return TokenResponse(access_token=token, role=user.role)


def _safe_filename(prefix: str, name: str, extension: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = "-".join("".join(char if char.isalnum() else " " for char in ascii_name.lower()).split()) or "sede"
    return f"{prefix}-{slug}.{extension}"


def client_host(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def audit(db: Session, actor: User | None, action: str, entity_type: str, entity_id: str | None, summary: str) -> None:
    db.add(AuditEvent(actor_email=actor.email if actor else "sistema", action=action, entity_type=entity_type, entity_id=entity_id, summary=summary))


@router.get("/audit-events", response_model=list[AuditEventResponse])
def list_audit_events(
    limit: int = 200,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[AuditEvent]:
    return list(db.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(min(max(limit, 1), 1000))))


@router.get("/audit-events/export.csv")
def audit_export_csv(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> StreamingResponse:
    rows = [["fecha_utc", "quien", "accion", "tipo", "id_entidad", "detalle"]]
    for event in db.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(5000)):
        rows.append([as_utc(event.occurred_at).isoformat(), event.actor_email, event.action, event.entity_type, event.entity_id or "", event.summary])
    return _csv_response(rows, "auditoria")


@router.get("/users", response_model=list[UserResponse])
def list_users(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[User]:
    return list(db.scalars(select(User).order_by(User.email)))


@router.post("/auth/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> User:
    email = payload.email.lower()
    if db.scalar(select(User).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail={"code": "EMAIL_TAKEN", "message": "Ya existe un usuario con ese correo"})
    user = User(email=email, password_hash=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.flush()
    audit(db, actor, "user.create", "user", user.id, f"Creó usuario {email} con rol {payload.role}")
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(user_id: str, payload: UserUpdate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail={"code": "USER_NOT_FOUND", "message": "Usuario no encontrado"})
    if user.id == actor.id and (payload.is_active is False or (payload.role is not None and payload.role != "admin")):
        raise HTTPException(status_code=409, detail={"code": "SELF_LOCKOUT", "message": "No puedes desactivarte ni quitarte el rol de administrador"})
    if payload.role is not None and payload.role != user.role:
        audit(db, actor, "user.role", "user", user.id, f"Cambió rol de {user.email} a {payload.role}")
        user.role = payload.role
    if payload.is_active is not None and payload.is_active != user.is_active:
        verb = "Activó" if payload.is_active else "Desactivó"
        audit(db, actor, "user.activate" if payload.is_active else "user.deactivate", "user", user.id, f"{verb} usuario {user.email}")
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return user


@router.post("/notification-channels", response_model=NotificationChannelResponse, status_code=status.HTTP_201_CREATED)
def create_channel(payload: NotificationChannelCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> NotificationChannel:
    channel = NotificationChannel(kind=payload.kind, name=payload.name, target=payload.target)
    db.add(channel)
    db.flush()
    audit(db, actor, "channel.create", "channel", channel.id, f"Creó canal {payload.kind} “{payload.name}”")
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
    filename = _safe_filename("informe", site.name, "pdf")
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/auth/me", response_model=UserResponse)
def me(user: User = Depends(current_user)) -> User:
    return user


@router.post("/sites", response_model=SiteResponse, status_code=status.HTTP_201_CREATED)
def create_site(payload: SiteCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> Site:
    site = Site(name=payload.name, location=payload.location)
    db.add(site)
    db.flush()
    audit(db, actor, "site.create", "site", site.id, f"Creó sede “{payload.name}”")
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


@router.get("/sites/export.csv")
def sites_export_csv(_: User = Depends(current_user), db: Session = Depends(get_db)) -> StreamingResponse:
    rows = [["id", "nombre", "ubicacion", "ultima_senal_utc", "dispositivos_activos"]]
    for site in db.scalars(select(Site).order_by(Site.name)):
        present = sum(device.is_present for device in site.devices)
        last_seen = as_utc(site.last_seen_at).isoformat() if site.last_seen_at else ""
        rows.append([site.id, site.name, site.location, last_seen, present])
    return _csv_response(rows, "sedes")


@router.get("/sites/{site_id}", response_model=SiteResponse)
def get_site(site_id: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> Site:
    return _get_site_or_404(db, site_id)


@router.patch("/sites/{site_id}", response_model=SiteResponse)
def update_site(site_id: str, payload: SiteUpdate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> Site:
    site = _get_site_or_404(db, site_id)
    previous_name = site.name
    if payload.name is not None:
        site.name = payload.name
    if payload.location is not None:
        site.location = payload.location
    for field in PLAN_FIELDS:
        if field in payload.model_fields_set:
            setattr(site, field, getattr(payload, field))
    audit(db, actor, "site.update", "site", site.id, f"Editó sede “{previous_name}” → “{site.name}”")
    db.commit()
    db.refresh(site)
    return site


@router.delete("/sites/{site_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_site(site_id: str, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    site = _get_site_or_404(db, site_id)
    audit(db, actor, "site.delete", "site", site.id, f"Eliminó sede “{site.name}”")
    db.delete(site)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/agents", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
def create_agent(payload: AgentCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> Agent:
    site = db.get(Site, payload.site_id)
    if site is None:
        raise HTTPException(status_code=404, detail={"code": "SITE_NOT_FOUND", "message": "Site not found"})
    agent = Agent(site_id=payload.site_id, name=payload.name, token=payload.token)
    db.add(agent)
    db.flush()
    audit(db, actor, "agent.create", "agent", agent.id, f"Creó agente “{payload.name}” en sede “{site.name}”")
    db.commit()
    db.refresh(agent)
    return agent


@router.patch("/sites/{site_id}/devices/{mac_address}", response_model=DashboardDevice)
def update_device(site_id: str, mac_address: str, payload: DeviceUpdate, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> Device:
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
    if not hmac.compare_digest((authorization or "").encode(), f"Bearer {agent.token}".encode()):
        raise HTTPException(status_code=401, detail={"code": "INVALID_AGENT_TOKEN", "message": "Invalid agent token"})

    captured_at = payload.captured_at
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=timezone.utc)
    site_id = _resolve_network_site(db, agent, payload)
    devices = payload.unique_devices()
    existing = {device.mac_address: device for device in db.scalars(select(Device).where(Device.site_id == site_id))}
    incoming = {item.mac_address for item in devices}
    for device in existing.values():
        if device.is_present and device.mac_address not in incoming:
            db.add(PresenceEvent(site_id=site_id, mac_address=device.mac_address, event_type="disconnected", occurred_at=captured_at))
        device.is_present = False
    for item in devices:
        device = existing.get(item.mac_address)
        if device is None:
            device = Device(site_id=site_id, mac_address=item.mac_address)
            db.add(device)
            db.add(PresenceEvent(site_id=site_id, mac_address=item.mac_address, event_type="connected", occurred_at=captured_at))
        elif not device.is_present:
            db.add(PresenceEvent(site_id=site_id, mac_address=item.mac_address, event_type="connected", occurred_at=captured_at))
        classification = classify_device(item.mac_address, item.ip_address, item.hostname)
        device.ip_address = item.ip_address
        device.manufacturer = item.manufacturer or classification.manufacturer
        device.device_type = classification.device_type
        device.randomized_mac = classification.randomized_mac
        if item.hostname:
            device.hostname = item.hostname
        if item.category != "unknown" or device.category is None:
            device.category = item.category
        device.is_present = True
        device.last_seen_at = captured_at
    site = db.get(Site, site_id)
    previous = _site_alert_state(db, site)
    site.last_seen_at = captured_at
    site.internet_reachable = payload.internet_reachable
    site.latency_ms = payload.latency_ms
    if payload.download_mbps is not None:
        site.download_mbps = payload.download_mbps
    if payload.network_name:
        site.network_name = payload.network_name
    if payload.internet_reachable is not None:
        db.add(HealthMeasurement(site_id=site_id, internet_reachable=payload.internet_reachable, latency_ms=payload.latency_ms, measured_at=captured_at))
        _track_outage(db, site_id, payload.internet_reachable, captured_at)
    if payload.speed_method and (payload.download_mbps is not None or payload.upload_mbps is not None):
        db.add(SpeedTest(site_id=site_id, measured_at=captured_at, download_mbps=payload.download_mbps, upload_mbps=payload.upload_mbps, method=payload.speed_method))
    db.commit()
    current = _site_alert_state(db, site)
    for transition, alert in compute_transitions(previous, current):
        dispatch_alert(db, site.name, transition, alert, site.id)
    db.commit()
    return SnapshotResponse(received_devices=len(devices), processed_at=now())


def _track_outage(db: Session, site_id: str, reachable: bool, at: datetime) -> None:
    open_outage = db.scalar(select(Outage).where(Outage.site_id == site_id, Outage.ended_at.is_(None)).order_by(Outage.started_at.desc()).limit(1))
    if not reachable and open_outage is None:
        db.add(Outage(site_id=site_id, started_at=at))
    elif reachable and open_outage is not None:
        open_outage.ended_at = at
        open_outage.duration_seconds = max(0, int((at - as_utc(open_outage.started_at)).total_seconds()))


def _evidence(db: Session, site: Site, start: datetime | None, end: datetime | None) -> dict:
    end = as_utc(end) if end else now()
    start = as_utc(start) if start else end - timedelta(days=30)
    if start >= end:
        raise HTTPException(status_code=422, detail={"code": "INVALID_RANGE", "message": "La fecha inicial debe ser anterior a la final"})
    reachability = list(db.scalars(select(HealthMeasurement.internet_reachable).where(HealthMeasurement.site_id == site.id, HealthMeasurement.measured_at >= start, HealthMeasurement.measured_at <= end)))
    tests = list(db.scalars(select(SpeedTest).where(SpeedTest.site_id == site.id, SpeedTest.measured_at >= start, SpeedTest.measured_at <= end).order_by(SpeedTest.measured_at)))
    outages = db.scalars(
        select(Outage)
        .where(Outage.site_id == site.id, Outage.started_at <= end, (Outage.ended_at.is_(None)) | (Outage.ended_at >= start))
        .order_by(Outage.started_at)
    )
    outage_rows = [
        {
            "started_at": as_utc(outage.started_at).isoformat(),
            "ended_at": as_utc(outage.ended_at).isoformat() if outage.ended_at else None,
            "duration_seconds": outage.duration_seconds,
        }
        for outage in outages
    ]
    summary = summarize_evidence(
        reachability,
        [test.download_mbps for test in tests if test.download_mbps is not None],
        [test.upload_mbps for test in tests if test.upload_mbps is not None],
        site.download_mbps_contratado,
        site.upload_mbps_contratado,
        site.disponibilidad_prometida_pct,
    )
    return {
        "site_id": site.id,
        "site_name": site.name,
        "from": start.isoformat(),
        "to": end.isoformat(),
        "contract": {"download_mbps": site.download_mbps_contratado, "upload_mbps": site.upload_mbps_contratado, "availability_percent": site.disponibilidad_prometida_pct},
        **summary,
        "outages": outage_rows,
        "total_outage_seconds": sum(row["duration_seconds"] or 0 for row in outage_rows),
        "speed_samples": [
            {"measured_at": as_utc(test.measured_at).isoformat(), "download_mbps": test.download_mbps, "upload_mbps": test.upload_mbps, "method": test.method}
            for test in tests
        ],
    }


@router.get("/sites/{site_id}/evidence")
def site_evidence(
    site_id: str,
    start: datetime | None = Query(default=None, alias="from"),
    end: datetime | None = Query(default=None, alias="to"),
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    return _evidence(db, _get_site_or_404(db, site_id), start, end)


@router.get("/sites/{site_id}/evidence.pdf")
def site_evidence_pdf(
    site_id: str,
    start: datetime | None = Query(default=None, alias="from"),
    end: datetime | None = Query(default=None, alias="to"),
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Response:
    site = _get_site_or_404(db, site_id)
    pdf = build_breach_report_pdf(_evidence(db, site, start, end))
    filename = _safe_filename("incumplimiento", site.name, "pdf")
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _resolve_network_site(db: Session, agent: Agent, payload: SnapshotIn) -> str:
    if not payload.network_fingerprint:
        return agent.site_id
    fingerprint = payload.network_fingerprint.lower()
    network = db.scalar(select(Network).where(Network.fingerprint == fingerprint))
    if network is not None:
        if payload.gateway_ip:
            network.gateway_ip = payload.gateway_ip
        return network.site_id
    origin = db.get(Site, agent.site_id)
    origin_is_unused = (
        origin is not None
        and origin.last_seen_at is None
        and not db.scalar(select(Network).where(Network.site_id == origin.id))
    )
    if origin_is_unused:
        site_id = origin.id
    else:
        label = payload.gateway_ip or fingerprint
        site = Site(name=f"Red {label}", location="Detectada automáticamente")
        db.add(site)
        db.flush()
        audit(db, actor=None, action="network.detected", entity_type="site", entity_id=site.id, summary=f"Red nueva detectada por gateway {fingerprint}")
        site_id = site.id
    db.add(Network(fingerprint=fingerprint, site_id=site_id, gateway_ip=payload.gateway_ip))
    return site_id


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





@router.get("/alerts", response_model=list[AlertEventResponse])
def list_alerts(
    limit: int = 200,
    site_id: str | None = None,
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[AlertEvent]:
    query = select(AlertEvent).order_by(AlertEvent.occurred_at.desc(), AlertEvent.id.desc()).limit(min(max(limit, 1), 1000))
    if site_id is not None:
        query = query.where(AlertEvent.site_id == site_id)
    return list(db.scalars(query))


@router.post("/sites/{site_id}/alerts/{alert}/ack", response_model=AlertAckResponse)
def acknowledge_alert(site_id: str, alert: str, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> AlertAcknowledgement:
    site = _get_site_or_404(db, site_id)
    if alert not in ALERT_KEYS:
        raise HTTPException(status_code=404, detail={"code": "ALERT_NOT_FOUND", "message": "Alerta desconocida"})
    ack = db.scalar(select(AlertAcknowledgement).where(AlertAcknowledgement.site_id == site_id, AlertAcknowledgement.alert == alert))
    if ack is None:
        ack = AlertAcknowledgement(site_id=site_id, alert=alert, acknowledged_by=actor.email)
        db.add(ack)
        audit(db, actor, "alert.acknowledge", "site", site.id, f"Reconoció alerta “{alert}” en sede “{site.name}”")
    else:
        ack.acknowledged_by = actor.email
        ack.acknowledged_at = now()
    db.commit()
    db.refresh(ack)
    return ack


@router.delete("/sites/{site_id}/alerts/{alert}/ack", status_code=status.HTTP_204_NO_CONTENT)
def clear_alert_ack(site_id: str, alert: str, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> Response:
    site = _get_site_or_404(db, site_id)
    ack = db.scalar(select(AlertAcknowledgement).where(AlertAcknowledgement.site_id == site_id, AlertAcknowledgement.alert == alert))
    if ack is not None:
        db.delete(ack)
        audit(db, actor, "alert.reopen", "site", site.id, f"Quitó reconocimiento de “{alert}” en sede “{site.name}”")
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sites/{site_id}/history", response_model=list[HistoryPoint])
def site_history(site_id: str, range: str = "24h", _: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    _get_site_or_404(db, site_id)
    if range not in HISTORY_SPANS:
        raise HTTPException(status_code=422, detail={"code": "INVALID_RANGE", "message": "El rango debe ser 24h o 7d"})
    span, bucket_minutes = HISTORY_SPANS[range]
    since = now() - span
    measurements = db.scalars(select(HealthMeasurement).where(HealthMeasurement.site_id == site_id, HealthMeasurement.measured_at >= since))
    buckets: dict[datetime, list[HealthMeasurement]] = {}
    for measurement in measurements:
        measured_at = as_utc(measurement.measured_at)
        minutes_since_epoch = int(measured_at.timestamp() // 60)
        key = datetime.fromtimestamp((minutes_since_epoch // bucket_minutes) * bucket_minutes * 60, tz=timezone.utc)
        buckets.setdefault(key, []).append(measurement)
    points = []
    for key in sorted(buckets):
        group = buckets[key]
        latencies = [m.latency_ms for m in group if m.latency_ms is not None]
        points.append(
            {
                "bucket": key,
                "availability_percent": round(sum(m.internet_reachable for m in group) / len(group) * 100, 1),
                "average_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
                "samples": len(group),
            }
        )
    return points


@router.get("/sites/{site_id}/export.csv")
def site_export_csv(site_id: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> StreamingResponse:
    site = _get_site_or_404(db, site_id)
    rows = [["mac", "ip", "hostname", "fabricante", "tipo", "categoria", "presente", "ultima_vez"]]
    for device in db.scalars(select(Device).where(Device.site_id == site.id).order_by(Device.mac_address)):
        rows.append([device.mac_address, device.ip_address or "", device.hostname or "", device.manufacturer or "", device.device_type, device.category, "si" if device.is_present else "no", as_utc(device.last_seen_at).isoformat()])
    return _csv_response(rows, f"equipos-{site.name}")


def _csv_response(rows: list[list], base_name: str) -> StreamingResponse:
    buffer = io.StringIO()
    csv.writer(buffer).writerows(rows)
    filename = _safe_filename(base_name, now().strftime("%Y%m%d-%H%M"), "csv")
    return StreamingResponse(
        iter(["\ufeff" + buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/alerts/export.csv")
def alerts_export_csv(_: User = Depends(current_user), db: Session = Depends(get_db)) -> StreamingResponse:
    rows = [["fecha_utc", "sede", "evento", "alerta"]]
    for event in db.scalars(select(AlertEvent).order_by(AlertEvent.occurred_at.desc()).limit(5000)):
        rows.append([as_utc(event.occurred_at).isoformat(), event.site_name, event.transition, event.alert])
    return _csv_response(rows, "alertas")


@router.post("/stream/ticket")
def stream_ticket(user: User = Depends(current_user)) -> dict:
    ticket = secrets.token_urlsafe(32)
    current = time.monotonic()
    with _stream_tickets_lock:
        for key in [key for key, (_, expires) in _stream_tickets.items() if expires < current]:
            del _stream_tickets[key]
        _stream_tickets[ticket] = (user.id, current + STREAM_TICKET_SECONDS)
    return {"ticket": ticket, "expires_in": STREAM_TICKET_SECONDS}


def consume_stream_ticket(ticket: str) -> str | None:
    with _stream_tickets_lock:
        entry = _stream_tickets.pop(ticket, None)
    if entry is None or entry[1] < time.monotonic():
        return None
    return entry[0]


@router.get("/stream")
def live_dashboard(ticket: str, db: Session = Depends(get_db)) -> StreamingResponse:
    user_id = consume_stream_ticket(ticket)
    user = db.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail={"code": "UNAUTHENTICATED", "message": "Ticket inválido o vencido"})
    return StreamingResponse(
        _dashboard_events(user.id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _dashboard_events(user_id: str):
    subscription = broadcaster.subscribe()
    try:
        while True:
            try:
                subscription.get(timeout=STREAM_HEARTBEAT_SECONDS)
                time.sleep(STREAM_DEBOUNCE_SECONDS)
                broadcaster.drain(subscription)
            except queue.Empty:
                pass
            with SessionLocal() as db:
                user = db.get(User, user_id)
                if user is None or not user.is_active:
                    return
                sites = [item.model_dump(mode="json") for item in dashboard(user, db)]
            yield f"event: dashboard\ndata: {json.dumps(sites)}\n\n"
    finally:
        broadcaster.unsubscribe(subscription)


@router.get("/sites/{site_id}/presence", response_model=list[PresenceEventResponse])
def presence(site_id: str, _: User = Depends(current_user), db: Session = Depends(get_db)) -> list[PresenceEvent]:
    if db.get(Site, site_id) is None:
        raise HTTPException(status_code=404, detail={"code": "SITE_NOT_FOUND", "message": "Site not found"})
    return list(db.scalars(select(PresenceEvent).where(PresenceEvent.site_id == site_id).order_by(PresenceEvent.occurred_at.desc()).limit(50)))


def _mac_or_422(mac_address: str) -> str:
    try:
        return normalize_mac(mac_address)
    except ValueError:
        raise HTTPException(status_code=422, detail={"code": "INVALID_MAC", "message": "Dirección MAC no válida"}) from None


@router.get("/devices/{mac_address}/export")
def export_device_data(mac_address: str, _: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    mac = _mac_or_422(mac_address)
    devices = list(db.scalars(select(Device).where(Device.mac_address == mac)))
    events = list(db.scalars(select(PresenceEvent).where(PresenceEvent.mac_address == mac).order_by(PresenceEvent.occurred_at)))
    if not devices and not events:
        raise HTTPException(status_code=404, detail={"code": "DEVICE_NOT_FOUND", "message": "No hay datos para esa MAC"})
    return {
        "mac_address": mac,
        "exported_at": now().isoformat(),
        "devices": [{"site_id": device.site_id, **DashboardDevice.model_validate(device).model_dump(mode="json")} for device in devices],
        "presence_events": [{"site_id": event.site_id, "event_type": event.event_type, "occurred_at": as_utc(event.occurred_at).isoformat()} for event in events],
    }


@router.delete("/devices/{mac_address}")
def erase_device_data(mac_address: str, actor: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    mac = _mac_or_422(mac_address)
    devices_deleted = db.execute(delete(Device).where(Device.mac_address == mac)).rowcount
    events_deleted = db.execute(delete(PresenceEvent).where(PresenceEvent.mac_address == mac)).rowcount
    audit(db, actor, "device.erase", "device", None, f"Borró los datos del equipo {mac[:8]}:••:••:•• ({devices_deleted} registros, {events_deleted} eventos)")
    db.commit()
    return {"devices_deleted": devices_deleted, "presence_events_deleted": events_deleted}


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
                    download_mbps_contratado=site.download_mbps_contratado,
                    upload_mbps_contratado=site.upload_mbps_contratado,
                    disponibilidad_prometida_pct=site.disponibilidad_prometida_pct,
                    network_name=site.network_name,
                    continuity_score=continuity_score(
                        availability_percent=round(sum(measurement.internet_reachable for measurement in measurements) / max(1, len(measurements)) * 100, 1),
                        latency_ms=site.latency_ms,
                        download_mbps=site.download_mbps,
                        incidents=sum(measurement.internet_reachable is False for measurement in measurements),
                    ),
                    alerts=_site_alert_state(db, site)["alerts"],
                    acknowledged_alerts=sorted(ack.alert for ack in db.scalars(select(AlertAcknowledgement).where(AlertAcknowledgement.site_id == site.id))),
                    recent_events=[PresenceEventResponse.model_validate(event) for event in db.scalars(select(PresenceEvent).where(PresenceEvent.site_id == site.id).order_by(PresenceEvent.occurred_at.desc()).limit(5))],
                    health_history=[HealthMeasurementResponse.model_validate(measurement) for measurement in measurements],
                    availability_percent=round(sum(measurement.internet_reachable for measurement in measurements) / max(1, len(measurements)) * 100, 1),
                    average_latency_ms=(round(sum(measurement.latency_ms for measurement in measurements if measurement.latency_ms is not None) / len([measurement for measurement in measurements if measurement.latency_ms is not None]), 1) if any(measurement.latency_ms is not None for measurement in measurements) else None),
                    devices=[DashboardDevice.model_validate(device) for device in devices],
            )
        )
    return result
