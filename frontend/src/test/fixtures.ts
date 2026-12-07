import type { Site } from '../types';

export function makeSite(overrides: Partial<Site> = {}): Site {
  return {
    id: 'site-1',
    name: 'Sede Central',
    location: 'Piura',
    status: 'online',
    device_count: 0,
    present_device_count: 0,
    unknown_device_count: 0,
    last_seen_at: '2026-12-06T12:00:00+00:00',
    internet_status: 'healthy',
    latency_ms: 20,
    download_mbps: 90,
    download_mbps_contratado: null,
    upload_mbps_contratado: null,
    disponibilidad_prometida_pct: null,
    network_name: 'Oficina 5G',
    continuity_score: 92,
    availability_percent: 100,
    average_latency_ms: 20,
    alerts: [],
    acknowledged_alerts: [],
    recent_events: [],
    devices: [],
    ...overrides,
  };
}
