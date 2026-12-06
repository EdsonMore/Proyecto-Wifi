import type { Site } from './types';

export type Health = 'critical' | 'warning' | 'ok' | 'offline';

export const HEALTH_LABEL: Record<Health, string> = {
  ok: 'Operativa',
  warning: 'Atención',
  critical: 'Crítica',
  offline: 'Sin señal',
};

export function activeAlerts(site: Site): string[] {
  return site.alerts.filter((alert) => !site.acknowledged_alerts.includes(alert));
}

export function siteHealth(site: Site): Health {
  const open = activeAlerts(site);
  if (site.status === 'offline') return 'offline';
  if (site.internet_status === 'down' || open.includes('critical_device')) return 'critical';
  if (site.status === 'degraded' || open.length > 0) return 'warning';
  return 'ok';
}

export function summarize(sites: Site[]) {
  const counts: Record<Health, number> = { ok: 0, warning: 0, critical: 0, offline: 0 };
  for (const site of sites) counts[siteHealth(site)] += 1;
  const total = sites.length;
  const operational = counts.ok;
  return {
    total,
    counts,
    operational,
    headline: total === 0 ? 'Sin sedes registradas' : `${operational} de ${total} sedes operativas`,
    tone: counts.critical > 0 || counts.offline > 0 ? 'danger' : counts.warning > 0 ? 'warning' : 'ok',
  } as const;
}
