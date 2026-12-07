export type Device = {
  mac_address: string;
  ip_address: string | null;
  hostname: string | null;
  manufacturer: string | null;
  device_type: string;
  randomized_mac: boolean;
  category: string;
  is_present: boolean;
};

export type SlaMonth = {
  month: string;
  samples: number;
  availability_percent: number;
  target_percent: number;
  compliant: boolean;
};

export type Me = { id: string; email: string; role: 'admin' | 'viewer' };

export type PresenceEvent = { id: number; mac_address: string; event_type: string; occurred_at: string };

export type Site = {
  id: string;
  name: string;
  location: string;
  status: 'online' | 'degraded' | 'offline';
  device_count: number;
  present_device_count: number;
  unknown_device_count: number;
  last_seen_at: string | null;
  internet_status: 'healthy' | 'down' | 'unknown';
  latency_ms: number | null;
  download_mbps: number | null;
  download_mbps_contratado: number | null;
  upload_mbps_contratado: number | null;
  disponibilidad_prometida_pct: number | null;
  network_name: string | null;
  continuity_score: number;
  availability_percent: number;
  average_latency_ms: number | null;
  alerts: string[];
  acknowledged_alerts: string[];
  recent_events: PresenceEvent[];
  devices: Device[];
};

export type Agent = { id: string; site_id: string; name: string; token: string };

export type Channel = { id: string; kind: string; name: string; enabled: boolean; target_hint: string };

export type User = { id: string; email: string; role: 'admin' | 'viewer'; is_active: boolean; created_at: string };

export type AuditEvent = {
  id: number;
  occurred_at: string;
  actor_email: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  summary: string;
};

export type AlertEvent = {
  id: number;
  site_id: string;
  site_name: string;
  transition: 'raised' | 'resolved';
  alert: string;
  occurred_at: string;
};

export type HistoryPoint = {
  bucket: string;
  availability_percent: number;
  average_latency_ms: number | null;
  samples: number;
};

export type SiteUpdate = {
  name: string;
  location: string;
  download_mbps_contratado: number | null;
  upload_mbps_contratado: number | null;
  disponibilidad_prometida_pct: number | null;
};
