import re
from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAC_PATTERN = re.compile(r"^[0-9a-f]{12}$")


def normalize_mac(value: str) -> str:
    compact = value.replace(":", "").replace("-", "").lower()
    if not MAC_PATTERN.fullmatch(compact):
        raise ValueError("invalid MAC address")
    return ":".join(compact[index : index + 2] for index in range(0, 12, 2))


class SiteCreate(BaseModel):
    model_config = ConfigDict(strict=True)
    name: Annotated[str, Field(min_length=1, max_length=120)]
    location: Annotated[str, Field(max_length=200)] = ""


Mbps = Annotated[float, Field(ge=0, le=100000)]
Percent = Annotated[float, Field(ge=0, le=100)]
PLAN_FIELDS = ("download_mbps_contratado", "upload_mbps_contratado", "disponibilidad_prometida_pct")


class SiteUpdate(BaseModel):
    model_config = ConfigDict(strict=True)
    name: Annotated[str, Field(min_length=1, max_length=120)] | None = None
    location: Annotated[str, Field(max_length=200)] | None = None
    download_mbps_contratado: Mbps | None = None
    upload_mbps_contratado: Mbps | None = None
    disponibilidad_prometida_pct: Percent | None = None


class SiteResponse(SiteCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    last_seen_at: datetime | None
    download_mbps_contratado: float | None = None
    upload_mbps_contratado: float | None = None
    disponibilidad_prometida_pct: float | None = None


class AgentCreate(BaseModel):
    model_config = ConfigDict(strict=True)
    site_id: str
    name: Annotated[str, Field(min_length=1, max_length=120)]
    token: Annotated[str, Field(min_length=16, max_length=128)]


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    site_id: str
    name: str
    token: str


class UserCreate(BaseModel):
    model_config = ConfigDict(strict=True)
    email: Annotated[str, Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
    password: Annotated[str, Field(min_length=10, max_length=128)]
    role: Annotated[str, Field(pattern=r"^(admin|viewer)$")] = "viewer"


class UserUpdate(BaseModel):
    model_config = ConfigDict(strict=True)
    role: Annotated[str, Field(pattern=r"^(admin|viewer)$")] | None = None
    is_active: bool | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    role: str
    is_active: bool
    created_at: datetime


class LoginIn(BaseModel):
    model_config = ConfigDict(strict=True)
    email: str
    password: str


class PasswordChange(BaseModel):
    model_config = ConfigDict(strict=True)
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Annotated[str, Field(min_length=10, max_length=128)]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str


class NotificationChannelCreate(BaseModel):
    model_config = ConfigDict(strict=True)
    kind: Annotated[str, Field(pattern=r"^(webhook|telegram|email|whatsapp)$")]
    name: Annotated[str, Field(min_length=1, max_length=120)]
    target: Annotated[str, Field(min_length=3, max_length=500)]


class NotificationChannelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    kind: str
    name: str
    enabled: bool
    target_hint: str

    @classmethod
    def from_channel(cls, channel) -> "NotificationChannelResponse":
        return cls(id=channel.id, kind=channel.kind, name=channel.name, enabled=channel.enabled, target_hint=_mask(channel.target))


def _mask(value: str) -> str:
    return value[:4] + "••••" if len(value) > 4 else "••••"


class SnapshotDevice(BaseModel):
    model_config = ConfigDict(strict=True)
    mac_address: str
    ip_address: str | None = None
    hostname: str | None = None
    manufacturer: str | None = None
    category: Annotated[str, Field(pattern=r"^(critical|authorized|guest|unknown)$")] = "unknown"

    @field_validator("mac_address")
    @classmethod
    def validate_mac(cls, value: str) -> str:
        return normalize_mac(value)


class SnapshotIn(BaseModel):
    captured_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    devices: list[SnapshotDevice] = Field(default_factory=list, max_length=2000)
    network_fingerprint: Annotated[str, Field(max_length=17)] | None = None
    gateway_ip: Annotated[str, Field(max_length=45)] | None = None
    internet_reachable: bool | None = None
    latency_ms: float | None = Field(default=None, ge=0, le=60000)
    download_mbps: float | None = Field(default=None, ge=0, le=100000)
    upload_mbps: float | None = Field(default=None, ge=0, le=100000)
    speed_method: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    network_name: Annotated[str, Field(min_length=1, max_length=64)] | None = None

    def unique_devices(self) -> list[SnapshotDevice]:
        return list({device.mac_address: device for device in self.devices}.values())


class SnapshotResponse(BaseModel):
    received_devices: int
    processed_at: datetime


class DeviceUpdate(BaseModel):
    category: Annotated[str, Field(pattern=r"^(critical|authorized|guest|unknown)$")] | None = None
    hostname: Annotated[str, Field(max_length=255)] | None = None


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class UtcModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @field_validator("*", mode="after")
    @classmethod
    def _force_utc(cls, value):
        return as_utc(value) if isinstance(value, datetime) else value


class AuditEventResponse(UtcModel):
    id: int
    occurred_at: datetime
    actor_email: str
    action: str
    entity_type: str
    entity_id: str | None
    summary: str


class AlertEventResponse(UtcModel):
    id: int
    site_id: str
    site_name: str
    transition: str
    alert: str
    occurred_at: datetime


class AlertAckResponse(BaseModel):
    site_id: str
    alert: str
    acknowledged_by: str
    acknowledged_at: datetime


class HistoryPoint(UtcModel):
    bucket: datetime
    availability_percent: float
    average_latency_ms: float | None
    samples: int


class HealthMeasurementResponse(UtcModel):
    internet_reachable: bool
    latency_ms: float | None
    measured_at: datetime


class PresenceEventResponse(UtcModel):
    id: int
    mac_address: str
    event_type: str
    occurred_at: datetime


class DashboardDevice(UtcModel):
    mac_address: str
    ip_address: str | None
    hostname: str | None
    manufacturer: str | None
    device_type: str
    randomized_mac: bool
    category: str
    is_present: bool
    last_seen_at: datetime


class DashboardSite(BaseModel):
    id: str
    name: str
    location: str
    status: str
    device_count: int
    present_device_count: int
    unknown_device_count: int
    last_seen_at: datetime | None
    model_config = ConfigDict(from_attributes=True)

    @field_validator("last_seen_at", mode="after")
    @classmethod
    def _utc_last_seen(cls, value):
        return as_utc(value)
    internet_status: str
    latency_ms: float | None
    download_mbps: float | None
    download_mbps_contratado: float | None = None
    upload_mbps_contratado: float | None = None
    disponibilidad_prometida_pct: float | None = None
    network_name: str | None = None
    continuity_score: int
    alerts: list[str]
    acknowledged_alerts: list[str]
    recent_events: list[PresenceEventResponse]
    health_history: list[HealthMeasurementResponse]
    availability_percent: float
    average_latency_ms: float | None
    devices: list[DashboardDevice]
