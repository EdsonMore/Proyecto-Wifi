import { useState } from 'react';
import { request } from './api';
import { activeAlerts } from './health';
import type { Site } from './types';

export const ALERT_LABELS: Record<string, string> = {
  unknown_devices: 'Equipo desconocido conectado',
  critical_device: 'Equipo crítico presente',
  internet_down: 'Internet sin conexión',
  unusual_arrival: 'Equipo nuevo a una hora inusual',
  site_offline: 'Sede sin señal',
};

export default function AlertList({
  site,
  isAdmin,
  onChanged,
  onError,
}: {
  site: Site;
  isAdmin: boolean;
  onChanged: () => void;
  onError: (message: string) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const open = activeAlerts(site);
  const acknowledged = site.alerts.filter((alert) => site.acknowledged_alerts.includes(alert));

  if (site.alerts.length === 0) return null;

  const toggle = async (alert: string, acknowledge: boolean) => {
    setBusy(alert);
    try {
      await request(`/api/v1/sites/${site.id}/alerts/${alert}/ack`, { method: acknowledge ? 'POST' : 'DELETE' });
      onChanged();
    } catch (reason) {
      onError((reason as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="alert-panel" aria-label="Alertas de la sede">
      {open.length > 0 && (
        <ul className="alert-list" aria-label="Alertas activas">
          {open.map((alert) => (
            <li key={alert}>
              <span>{ALERT_LABELS[alert] ?? alert}</span>
              {isAdmin && (
                <button className="btn ghost small" disabled={busy === alert} onClick={() => void toggle(alert, true)}>
                  Reconocer
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {acknowledged.length > 0 && (
        <ul className="alert-list acknowledged" aria-label="Alertas reconocidas">
          {acknowledged.map((alert) => (
            <li key={alert}>
              <span>{ALERT_LABELS[alert] ?? alert} <small className="muted">· reconocida</small></span>
              {isAdmin && (
                <button className="btn ghost small" disabled={busy === alert} onClick={() => void toggle(alert, false)}>
                  Reabrir
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
