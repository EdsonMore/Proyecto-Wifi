import { FormEvent, useEffect, useMemo, useState } from 'react';
import { API, ApiError, downloadCsv, downloadEvidence, downloadReport, getSession, request, setSession } from './api';
import AdminPanel from './AdminPanel';
import AlertList from './AlertList';
import HealthBar from './HealthBar';
import HistoryChart from './HistoryChart';
import Login from './Login';
import { useEscape } from './useEscape';
import { HEALTH_LABEL, siteHealth } from './health';
import type { Agent, Channel, Device, Me, Site, SiteUpdate, SlaMonth } from './types';

const FALLBACK_POLL_MS = 15000;
const CATEGORIES = [
  { value: 'unknown', label: 'Desconocido' },
  { value: 'authorized', label: 'Autorizado' },
  { value: 'critical', label: 'Crítico' },
  { value: 'guest', label: 'Invitado' },
] as const;
const CHANNEL_KINDS = [
  { value: 'webhook', label: 'Webhook', hint: 'URL que recibirá un POST JSON con el texto de la alerta' },
  { value: 'telegram', label: 'Telegram', hint: 'Formato: TOKEN_DEL_BOT|CHAT_ID' },
  { value: 'email', label: 'Correo', hint: 'Formato: host|puerto|usuario|clave|remitente|destino1,destino2' },
  { value: 'whatsapp', label: 'WhatsApp', hint: 'Formato: PHONE_NUMBER_ID|ACCESS_TOKEN|NUMERO_DESTINO' },
] as const;
const DEVICE_TYPE_LABELS: Record<string, string> = {
  router: 'Router / Gateway',
  computer: 'Computadora',
  phone: 'Teléfono',
  iot: 'Dispositivo IoT',
  printer: 'Impresora',
  virtual: 'Máquina virtual',
  unknown: 'Desconocido',
};

const dateTime = new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeStyle: 'medium' });
const timeOnly = new Intl.DateTimeFormat('es-PE', { timeStyle: 'medium' });

function formatDateTime(value: string | null) {
  return value ? dateTime.format(new Date(value)) : 'Sin datos';
}

function formatTime(value: string) {
  return timeOnly.format(new Date(value));
}

export default function App() {
  const [authenticated, setAuthenticated] = useState(() => Boolean(sessionStorage.getItem('continuidad.session')));
  const [sites, setSites] = useState<Site[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [lastSync, setLastSync] = useState<Date | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [showChannels, setShowChannels] = useState(false);
  const [showAdmin, setShowAdmin] = useState(false);
  const [me, setMe] = useState<Me | null>(null);
  const [editing, setEditing] = useState<Site | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Site | null>(null);
  const [setup, setSetup] = useState<{ site: Site; agent: Agent } | null>(null);
  const [copied, setCopied] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const isAdmin = me?.role === 'admin';

  useEffect(() => {
    if (!authenticated) return;
    request<Me>('/api/v1/auth/me').then(setMe).catch(() => setMe(null));
  }, [authenticated]);

  const logout = () => {
    setSession(null);
    setAuthenticated(false);
    setSites([]);
  };

  const applyDashboard = (data: Site[]) => {
    setSites(data);
    setError('');
    setLastSync(new Date());
    setLoading(false);
  };

  const loadDashboard = () =>
    request<Site[]>('/api/v1/dashboard')
      .then(applyDashboard)
      .catch((reason: ApiError) => {
        if (reason.status === 401) logout();
        else setError(reason.message);
      })
      .finally(() => setLoading(false));

  useEffect(() => {
    if (!authenticated) return;
    const token = getSession();
    if (!token) return;
    let source: EventSource | null = null;
    let fallback: number | null = null;
    let closed = false;

    const startPolling = () => {
      if (fallback === null) fallback = window.setInterval(() => void loadDashboard(), FALLBACK_POLL_MS);
    };
    const stopPolling = () => {
      if (fallback !== null) window.clearInterval(fallback);
      fallback = null;
    };

    const retry = () => {
      startPolling();
      if (!closed) window.setTimeout(() => void connect(), 3000);
    };

    const connect = async () => {
      if (closed) return;
      let ticket: string;
      try {
        ticket = (await request<{ ticket: string }>('/api/v1/stream/ticket', { method: 'POST' })).ticket;
      } catch (reason) {
        if ((reason as ApiError).status === 401) logout();
        else retry();
        return;
      }
      if (closed) return;
      source = new EventSource(`${API}/api/v1/stream?ticket=${encodeURIComponent(ticket)}`);
      source.addEventListener('dashboard', (event) => {
        stopPolling();
        applyDashboard(JSON.parse((event as MessageEvent).data) as Site[]);
      });
      source.onerror = () => {
        source?.close();
        retry();
      };
    };

    void loadDashboard();
    void connect();
    return () => {
      closed = true;
      source?.close();
      stopPolling();
    };
  }, [authenticated]);

  const selected = useMemo(() => sites.find((site) => site.id === selectedId) ?? sites[0] ?? null, [sites, selectedId]);

  const totals = useMemo(
    () => ({
      present: sites.reduce((total, site) => total + site.present_device_count, 0),
      unknown: sites.reduce((total, site) => total + site.unknown_device_count, 0),
      offline: sites.filter((site) => site.status === 'offline').length,
      internetDown: sites.filter((site) => site.internet_status === 'down').length,
    }),
    [sites],
  );

  if (!authenticated) {
    return <Login onSuccess={() => { setAuthenticated(true); setLoading(true); }} />;
  }

  const deleteSite = async (site: Site) => {
    try {
      await request(`/api/v1/sites/${site.id}`, { method: 'DELETE' });
      setPendingDelete(null);
      setSelectedId(null);
      await loadDashboard();
    } catch (reason) {
      setPendingDelete(null);
      setError((reason as Error).message);
    }
  };

  const saveSite = async (site: Site, payload: SiteUpdate) => {
    try {
      await request(`/api/v1/sites/${site.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
      setEditing(null);
      await loadDashboard();
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const updateDevice = async (siteId: string, device: Device, category: string) => {
    try {
      await request(`/api/v1/sites/${siteId}/devices/${device.mac_address}`, { method: 'PATCH', body: JSON.stringify({ category }) });
      await loadDashboard();
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const apiUrl = import.meta.env.VITE_API_URL ?? 'http://localhost:8080';
  const copyCommand = async (agent: Agent) => {
    await navigator.clipboard.writeText(`python agent\\main.py --server ${apiUrl} --agent-id ${agent.id} --token ${agent.token}`);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          <div>
            <strong>Continuidad</strong>
            <span>Red operativa</span>
          </div>
        </div>
        <nav aria-label="Principal">
          <a className="nav-item active" href="#sedes">Sedes</a>
          <a className="nav-item" href="#resumen">Resumen</a>
          <button className="nav-item as-button" onClick={() => setShowChannels(true)}>Notificaciones</button>
          {isAdmin && <button className="nav-item as-button" onClick={() => setShowAdmin(true)}>Administración</button>}
        </nav>
        <div className="sidebar-foot">
          <span className={`live-dot ${error ? 'is-error' : ''}`} />
          <span>{error ? 'Sin conexión con el servidor' : lastSync ? `Actualizado ${formatTime(lastSync.toISOString())}` : 'Conectando…'}</span>
          <span className="muted">{me?.email}</span>
          <button className="btn ghost small" onClick={() => setShowPassword(true)}>Cambiar contraseña</button>
          <button className="btn ghost small" onClick={logout}>Salir</button>
        </div>
      </aside>

      <main className="content">
        <header className="page-header">
          <div>
            <h1>Operación de sedes</h1>
            <p>Estado de Internet, inventario y alertas de cada sede en tiempo real.</p>
          </div>
          <div className="header-actions">
            <button className="btn ghost" onClick={() => void loadDashboard()}>Actualizar</button>
            {isAdmin && <button className="btn primary" onClick={() => setShowCreate(true)}>Nueva sede</button>}
          </div>
        </header>

        {error && (
          <div className="banner error" role="alert">
            <strong>No se pudo cargar el panel.</strong> {error}. Verifica que el backend esté activo.
          </div>
        )}

        {setup && (
          <section className="banner success" aria-live="polite">
            <div>
              <strong>Sede “{setup.site.name}” creada.</strong>
              <p>Ejecuta este comando en el equipo de la sede para iniciar el agente.</p>
              <code>python agent\main.py --server {apiUrl} --agent-id {setup.agent.id} --token {setup.agent.token}</code>
            </div>
            <div className="banner-actions">
              <button className="btn ghost" onClick={() => void copyCommand(setup.agent)}>{copied ? 'Copiado' : 'Copiar comando'}</button>
              <button className="btn icon" aria-label="Cerrar" onClick={() => setSetup(null)}>×</button>
            </div>
          </section>
        )}

        <HealthBar sites={sites} />

        <section id="resumen" className="summary" aria-label="Resumen">
          <Metric label="Sedes" value={sites.length} />
          <Metric label="Equipos activos" value={totals.present} />
          <Metric label="Equipos desconocidos" value={totals.unknown} tone={totals.unknown ? 'warning' : undefined} />
          <Metric label="Internet caído" value={totals.internetDown} tone={totals.internetDown ? 'danger' : undefined} />
          <Metric label="Sin señal" value={totals.offline} tone={totals.offline ? 'danger' : undefined} />
        </section>

        {loading && !sites.length ? (
          <div className="skeleton-grid" aria-label="Cargando sedes">
            {[0, 1, 2].map((item) => <div key={item} className="skeleton" />)}
          </div>
        ) : !sites.length ? (
          <section className="empty">
            <h2>Registra tu primera sede</h2>
            <p>Cada sede recibe un agente local que reporta dispositivos, Internet, latencia y velocidad. Tarda menos de un minuto.</p>
            {isAdmin && <button className="btn primary" onClick={() => setShowCreate(true)}>Nueva sede</button>}
          </section>
        ) : (
          <div className="workspace">
            <section id="sedes" className="site-list" aria-label="Sedes">
              {sites.map((site) => {
                const health = siteHealth(site);
                return (
                  <button
                    key={site.id}
                    className={`site-row ${selected?.id === site.id ? 'selected' : ''}`}
                    onClick={() => setSelectedId(site.id)}
                    aria-pressed={selected?.id === site.id}
                  >
                    <span className={`health-dot ${health}`} aria-hidden="true" />
                    <span className="site-row-main">
                      <strong>{site.name}</strong>
                      <small>{site.location || 'Ubicación no configurada'}{site.network_name ? ` · Wi-Fi ${site.network_name}` : ''}</small>
                    </span>
                    <span className={`badge ${health}`}>{HEALTH_LABEL[health]}</span>
                  </button>
                );
              })}
            </section>

            {selected && (
              <SiteDetail
                site={selected}
                isAdmin={Boolean(isAdmin)}
                onCategoryChange={updateDevice}
                onReport={() => downloadReport(selected.id, selected.name).catch((reason: Error) => setError(reason.message))}
                onEdit={() => setEditing(selected)}
                onDelete={() => setPendingDelete(selected)}
                onAlertsChanged={() => void loadDashboard()}
                onError={setError}
              />
            )}
          </div>
        )}

        {showCreate && (
          <CreateSiteDialog
            onClose={() => setShowCreate(false)}
            onCreated={(result) => {
              setSetup(result);
              setShowCreate(false);
              void loadDashboard();
            }}
            onError={setError}
          />
        )}

        {showChannels && <ChannelsDialog onClose={() => setShowChannels(false)} onError={setError} />}

        {showAdmin && me && <AdminPanel currentUserId={me.id} onClose={() => setShowAdmin(false)} onError={setError} />}

        {showPassword && <PasswordDialog onClose={() => setShowPassword(false)} />}
        {editing && <EditSiteDialog site={editing} onClose={() => setEditing(null)} onSave={(payload) => void saveSite(editing, payload)} />}

        {pendingDelete && (
          <ConfirmDialog
            title="Eliminar sede"
            tone="danger"
            confirmLabel="Eliminar sede"
            onCancel={() => setPendingDelete(null)}
            onConfirm={() => void deleteSite(pendingDelete)}
          >
            <p>
              Vas a eliminar <strong>{pendingDelete.name}</strong>. Se borran también su agente, sus equipos y su historial de salud.
            </p>
            <p className="muted">Esta acción no se puede deshacer. Si solo quieres dejar de recibir alertas, puedes conservar la sede.</p>
          </ConfirmDialog>
        )}
      </main>
    </div>
  );
}

function Metric({ label, value, tone }: { label: string; value: number; tone?: 'warning' | 'danger' }) {
  return (
    <article className="metric">
      <span>{label}</span>
      <strong className={tone}>{value}</strong>
    </article>
  );
}

function scoreTone(score: number) {
  if (score >= 85) return 'ok';
  if (score >= 60) return 'warning';
  return 'critical';
}

function SiteDetail({
  site,
  isAdmin,
  onCategoryChange,
  onReport,
  onEdit,
  onDelete,
  onAlertsChanged,
  onError,
}: {
  site: Site;
  isAdmin: boolean;
  onCategoryChange: (siteId: string, device: Device, category: string) => void;
  onReport: () => void;
  onEdit: () => void;
  onDelete: () => void;
  onAlertsChanged: () => void;
  onError: (message: string) => void;
}) {
  const [tab, setTab] = useState<'summary' | 'map' | 'sla'>('summary');
  const health = siteHealth(site);
  const activeDevices = site.devices.filter((device) => device.is_present);
  const statusLine =
    site.status === 'offline'
      ? 'Sin telemetría reciente'
      : site.internet_status === 'healthy'
        ? 'Internet operativo'
        : site.internet_status === 'down'
          ? 'Internet sin conexión'
          : 'Internet sin medir';

  return (
    <section className="site-detail" aria-label={`Detalle de ${site.name}`}>
      <header className="detail-header">
        <div>
          <h2>{site.name}</h2>
          <p>{site.location || 'Ubicación no configurada'}{site.network_name ? ` · Wi-Fi ${site.network_name}` : ''} · Última señal {formatDateTime(site.last_seen_at)}</p>
          {site.location === 'Detectada automáticamente' && (
            <p className="hint">Red detectada automáticamente. Ponle un nombre (por ejemplo “Casa” o “U”) con Editar.</p>
          )}
        </div>
        <div className="detail-actions">
          <span className={`badge ${health}`}>{HEALTH_LABEL[health]}</span>
          <button className="btn ghost" onClick={onReport}>Informe PDF</button>
          <button className="btn ghost" title="Evidencia de los últimos 30 días frente al plan contratado" onClick={() => void downloadEvidence(site.id, site.name).catch((reason: Error) => onError(reason.message))}>Incumplimiento PDF</button>
          <button className="btn ghost" onClick={() => void downloadCsv(`/api/v1/sites/${site.id}/export.csv`, 'equipos').catch((reason: Error) => onError(reason.message))}>Equipos CSV</button>
          {isAdmin && <button className="btn ghost" onClick={onEdit}>Editar</button>}
          {isAdmin && <button className="btn danger-ghost" onClick={onDelete}>Eliminar</button>}
        </div>
      </header>

      <div className="score-row">
        <div className={`score ${scoreTone(site.continuity_score)}`} aria-label={`Puntaje de continuidad ${site.continuity_score} de 100`}>
          <strong>{site.continuity_score}</strong>
          <span>/ 100</span>
        </div>
        <div>
          <h3>Puntaje de continuidad</h3>
          <p className="muted">Combina disponibilidad, latencia, velocidad e incidentes recientes.</p>
        </div>
      </div>

      <nav className="tabs" aria-label="Vistas de la sede">
        <button className={tab === 'summary' ? 'tab active' : 'tab'} onClick={() => setTab('summary')}>Resumen</button>
        <button className={tab === 'map' ? 'tab active' : 'tab'} onClick={() => setTab('map')}>Mapa de red</button>
        <button className={tab === 'sla' ? 'tab active' : 'tab'} onClick={() => setTab('sla')}>SLA mensual</button>
      </nav>

      {tab === 'map' && <NetworkMap site={site} />}
      {tab === 'sla' && <SlaPanel siteId={site.id} />}
      {tab === 'summary' && (
        <>
          <AlertList site={site} isAdmin={isAdmin} onChanged={onAlertsChanged} onError={onError} />

          <div className="detail-grid">
            <div className="stat">
              <span>Internet</span>
              <strong className={site.internet_status === 'down' ? 'danger' : ''}>{statusLine}</strong>
            </div>
            <div className="stat">
              <span>Latencia</span>
              <strong>{site.latency_ms !== null ? `${site.latency_ms} ms` : '—'}</strong>
            </div>
            <div className="stat">
              <span>Descarga</span>
              <strong>{site.download_mbps !== null ? `${site.download_mbps} Mbps` : '—'}</strong>
            </div>
            <div className="stat">
              <span>Disponibilidad</span>
              <strong>{site.availability_percent}%</strong>
            </div>
          </div>

          <HistoryChart siteId={site.id} />

          <div className="detail-columns">
            <div className="panel">
              <h3>Equipos activos <span className="count">{activeDevices.length}</span></h3>
              {activeDevices.length === 0 ? (
                <p className="muted">No hay equipos presentes en este momento.</p>
              ) : (
                <ul className="device-table">
                  {activeDevices.map((device) => (
                    <li key={device.mac_address}>
                      <div>
                        <strong>{device.hostname || device.manufacturer || 'Equipo sin nombre'}</strong>
                        <small>
                          {DEVICE_TYPE_LABELS[device.device_type] ?? 'Desconocido'} · {device.ip_address ?? '—'} · {device.mac_address}
                        </small>
                      </div>
                      <select
                        aria-label={`Categoría de ${device.mac_address}`}
                        value={device.category}
                        disabled={!isAdmin}
                        onChange={(event) => onCategoryChange(site.id, device, event.target.value)}
                      >
                        {CATEGORIES.map((category) => <option key={category.value} value={category.value}>{category.label}</option>)}
                      </select>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="panel">
              <h3>Actividad reciente</h3>
              {site.recent_events.length === 0 ? (
                <p className="muted">Aún no hay eventos de presencia.</p>
              ) : (
                <ul className="event-list">
                  {site.recent_events.slice(0, 6).map((event) => (
                    <li key={event.id}>
                      <span className={`event-type ${event.event_type}`}>{event.event_type === 'connected' ? 'Entró' : 'Salió'}</span>
                      <span>{event.mac_address}</span>
                      <time dateTime={event.occurred_at}>{formatDateTime(event.occurred_at)}</time>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </>
      )}
    </section>
  );
}

function NetworkMap({ site }: { site: Site }) {
  const present = site.devices.filter((device) => device.is_present);
  const radius = 150;
  const center = 200;
  const gatewayIndex = present.findIndex((device) => device.device_type === 'router');
  const gateway = gatewayIndex >= 0 ? present[gatewayIndex] : null;
  const others = present.filter((_, index) => index !== gatewayIndex);
  const nodeTone = (device: Device) => (device.category === 'critical' ? 'critical' : device.category === 'unknown' ? 'warning' : 'ok');

  return (
    <div className="network-map" aria-label="Mapa de red de la sede">
      <svg viewBox="0 0 400 400" role="img" aria-label={`${present.length} equipos activos`}>
        {others.map((device, index) => {
          const angle = (index / Math.max(others.length, 1)) * Math.PI * 2 - Math.PI / 2;
          const x = center + radius * Math.cos(angle);
          const y = center + radius * Math.sin(angle);
          return <line key={`line-${device.mac_address}`} x1={center} y1={center} x2={x} y2={y} className="map-link" />;
        })}
        <circle cx={center} cy={center} r={34} className={`map-node gateway ${site.internet_status === 'down' ? 'critical' : 'ok'}`} />
        <text x={center} y={center + 4} textAnchor="middle" className="map-label">{gateway ? 'Gateway' : 'Sede'}</text>
        {others.map((device, index) => {
          const angle = (index / Math.max(others.length, 1)) * Math.PI * 2 - Math.PI / 2;
          const x = center + radius * Math.cos(angle);
          const y = center + radius * Math.sin(angle);
          return (
            <g key={device.mac_address}>
              <circle cx={x} cy={y} r={20} className={`map-node ${nodeTone(device)}`} />
              <text x={x} y={y + 36} textAnchor="middle" className="map-caption">{(device.hostname || device.manufacturer || DEVICE_TYPE_LABELS[device.device_type] || 'Equipo').slice(0, 14)}</text>
            </g>
          );
        })}
      </svg>
      <ul className="map-legend" aria-label="Leyenda">
        <li><span className="legend-dot ok" /> Normal</li>
        <li><span className="legend-dot warning" /> Desconocido</li>
        <li><span className="legend-dot critical" /> Crítico o Internet caído</li>
        <li><span className="legend-dot" /> {gateway ? `Gateway detectado (${gateway.ip_address ?? '—'})` : 'Sin gateway identificado'}</li>
      </ul>
    </div>
  );
}

function SlaPanel({ siteId }: { siteId: string }) {
  const [months, setMonths] = useState<SlaMonth[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    request<SlaMonth[]>(`/api/v1/sites/${siteId}/sla`)
      .then(setMonths)
      .catch((reason: Error) => setError(reason.message));
  }, [siteId]);

  if (error) return <p className="form-error" role="alert">{error}</p>;
  if (!months) return <div className="skeleton" aria-label="Cargando SLA" />;
  if (months.length === 0) return <p className="muted">Aún no hay historial suficiente para calcular el SLA.</p>;

  return (
    <table className="sla-table">
      <thead>
        <tr>
          <th scope="col">Mes</th>
          <th scope="col">Disponibilidad</th>
          <th scope="col">Objetivo</th>
          <th scope="col">Cumplimiento</th>
        </tr>
      </thead>
      <tbody>
        {months.map((item) => (
          <tr key={item.month}>
            <td>{item.month}</td>
            <td>{item.availability_percent}%</td>
            <td>{item.target_percent}%</td>
            <td><span className={`badge ${item.compliant ? 'ok' : 'critical'}`}>{item.compliant ? 'Cumple' : 'Incumple'}</span></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ConfirmDialog({
  title,
  tone,
  confirmLabel,
  children,
  onCancel,
  onConfirm,
}: {
  title: string;
  tone: 'danger' | 'primary';
  confirmLabel: string;
  children: React.ReactNode;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  useEscape(onCancel);
  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onCancel(); }}>
      <div className="dialog" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title">
        <h2 id="confirm-title">{title}</h2>
        <div className="confirm-body">{children}</div>
        <div className="dialog-actions">
          <button type="button" className="btn ghost" onClick={onCancel} autoFocus>Cancelar</button>
          <button type="button" className={tone === 'danger' ? 'btn danger' : 'btn primary'} onClick={onConfirm}>{confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}

function PasswordDialog({ onClose }: { onClose: () => void }) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirm, setConfirm] = useState('');
  const [message, setMessage] = useState('');
  const [done, setDone] = useState(false);
  useEscape(onClose);
  const mismatch = confirm.length > 0 && next !== confirm;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const result = await request<{ access_token: string }>('/api/v1/auth/password', {
        method: 'POST',
        body: JSON.stringify({ current_password: current, new_password: next }),
      });
      setSession(result.access_token);
      setDone(true);
      setMessage('Contraseña actualizada. Las demás sesiones abiertas se cerraron.');
    } catch (reason) {
      setMessage((reason as Error).message);
    }
  };
  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <form className="dialog" role="dialog" aria-modal="true" aria-labelledby="password-title" onSubmit={(event) => void submit(event)}>
        <h2 id="password-title">Cambiar contraseña</h2>
        <label>
          Contraseña actual
          <input type="password" autoComplete="current-password" value={current} onChange={(event) => setCurrent(event.target.value)} required autoFocus />
        </label>
        <label>
          Nueva contraseña (mínimo 10 caracteres)
          <input type="password" autoComplete="new-password" minLength={10} value={next} onChange={(event) => setNext(event.target.value)} required />
        </label>
        <label>
          Repite la nueva contraseña
          <input type="password" autoComplete="new-password" value={confirm} onChange={(event) => setConfirm(event.target.value)} required aria-invalid={mismatch} />
        </label>
        {mismatch && <p className="muted" role="alert">Las contraseñas no coinciden.</p>}
        {message && <p className="muted" role="status">{message}</p>}
        <div className="dialog-actions">
          <button type="button" className="btn ghost" onClick={onClose}>{done ? 'Cerrar' : 'Cancelar'}</button>
          {!done && <button type="submit" className="btn primary" disabled={next.length < 10 || next !== confirm}>Guardar</button>}
        </div>
      </form>
    </div>
  );
}

const toNumberOrNull = (value: string) => (value.trim() === '' ? null : Number(value));
const fromNumber = (value: number | null) => (value === null ? '' : String(value));

function EditSiteDialog({ site, onClose, onSave }: { site: Site; onClose: () => void; onSave: (payload: SiteUpdate) => void }) {
  const [name, setName] = useState(site.name);
  const [location, setLocation] = useState(site.location);
  const [download, setDownload] = useState(fromNumber(site.download_mbps_contratado));
  const [upload, setUpload] = useState(fromNumber(site.upload_mbps_contratado));
  const [availability, setAvailability] = useState(fromNumber(site.disponibilidad_prometida_pct));
  useEscape(onClose);
  const submit = () =>
    onSave({
      name,
      location,
      download_mbps_contratado: toNumberOrNull(download),
      upload_mbps_contratado: toNumberOrNull(upload),
      disponibilidad_prometida_pct: toNumberOrNull(availability),
    });
  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <form className="dialog" role="dialog" aria-modal="true" aria-labelledby="edit-title" onSubmit={(event) => { event.preventDefault(); submit(); }}>
        <h2 id="edit-title">Editar sede</h2>
        <p className="muted">Cambia el nombre, la ubicación o el plan contratado. Los datos de telemetría se conservan.</p>
        <label>
          Nombre
          <input value={name} onChange={(event) => setName(event.target.value)} required autoFocus />
        </label>
        <label>
          Ubicación
          <input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Ej. Piura" />
        </label>
        <fieldset className="plan-fields">
          <legend>Plan contratado con el proveedor</legend>
          <label>
            Descarga (Mbps)
            <input type="number" min="0" step="0.1" value={download} onChange={(event) => setDownload(event.target.value)} />
          </label>
          <label>
            Subida (Mbps)
            <input type="number" min="0" step="0.1" value={upload} onChange={(event) => setUpload(event.target.value)} />
          </label>
          <label>
            Disponibilidad prometida (%)
            <input type="number" min="0" max="100" step="0.01" value={availability} onChange={(event) => setAvailability(event.target.value)} />
          </label>
        </fieldset>
        <div className="dialog-actions">
          <button type="button" className="btn ghost" onClick={onClose}>Cancelar</button>
          <button type="submit" className="btn primary" disabled={!name.trim()}>Guardar</button>
        </div>
      </form>
    </div>
  );
}

function CreateSiteDialog({
  onClose,
  onCreated,
  onError,
}: {
  onClose: () => void;
  onCreated: (result: { site: Site; agent: Agent }) => void;
  onError: (message: string) => void;
}) {
  const [name, setName] = useState('');
  const [location, setLocation] = useState('');
  const [submitting, setSubmitting] = useState(false);
  useEscape(onClose);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    try {
      const site = await request<Site>('/api/v1/sites', { method: 'POST', body: JSON.stringify({ name, location }) });
      const agent = await request<Agent>('/api/v1/agents', { method: 'POST', body: JSON.stringify({ site_id: site.id, name: 'Agente local', token: crypto.randomUUID() }) });
      onCreated({ site, agent });
    } catch (reason) {
      onError((reason as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <form className="dialog" role="dialog" aria-modal="true" aria-labelledby="create-title" onSubmit={submit}>
        <h2 id="create-title">Nueva sede</h2>
        <p className="muted">Crea la sede y obtendrás el comando para conectar su agente.</p>
        <label>
          Nombre de la sede
          <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Ej. Oficina central" required autoFocus />
        </label>
        <label>
          Ubicación <span className="muted">(opcional)</span>
          <input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Ej. Piura" />
        </label>
        <div className="dialog-actions">
          <button type="button" className="btn ghost" onClick={onClose}>Cancelar</button>
          <button type="submit" className="btn primary" disabled={submitting || !name.trim()}>{submitting ? 'Creando…' : 'Crear sede'}</button>
        </div>
      </form>
    </div>
  );
}

function ChannelsDialog({ onClose, onError }: { onClose: () => void; onError: (message: string) => void }) {
  const [channels, setChannels] = useState<Channel[]>([]);
  useEscape(onClose);
  const [kind, setKind] = useState<(typeof CHANNEL_KINDS)[number]['value']>('webhook');
  const [name, setName] = useState('');
  const [target, setTarget] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    request<Channel[]>('/api/v1/notification-channels').then(setChannels).catch((reason: Error) => onError(reason.message));
  }, []);

  const selectedKind = CHANNEL_KINDS.find((item) => item.value === kind)!;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const created = await request<Channel>('/api/v1/notification-channels', { method: 'POST', body: JSON.stringify({ kind, name, target }) });
      setChannels((current) => [...current, created]);
      setName('');
      setTarget('');
    } catch (reason) {
      onError((reason as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="dialog wide" role="dialog" aria-modal="true" aria-labelledby="channels-title">
        <div className="dialog-head">
          <h2 id="channels-title">Notificaciones</h2>
          <button className="btn icon" aria-label="Cerrar" onClick={onClose}>×</button>
        </div>
        <p className="muted">Recibe alertas cuando una sede cambia de estado. Solo se avisa al aparecer o resolverse una alerta.</p>

        {channels.length > 0 ? (
          <ul className="channel-list">
            {channels.map((channel) => (
              <li key={channel.id}>
                <div>
                  <strong>{channel.name}</strong>
                  <small>{CHANNEL_KINDS.find((item) => item.value === channel.kind)?.label} · {channel.target_hint}</small>
                </div>
                <span className={`badge ${channel.enabled ? 'ok' : 'offline'}`}>{channel.enabled ? 'Activo' : 'Pausado'}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted">Aún no hay canales configurados.</p>
        )}

        <form className="channel-form" onSubmit={submit}>
          <label>
            Tipo
            <select value={kind} onChange={(event) => setKind(event.target.value as typeof kind)}>
              {CHANNEL_KINDS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label>
            Nombre
            <input value={name} onChange={(event) => setName(event.target.value)} placeholder="Ej. Equipo de soporte" required />
          </label>
          <label>
            Destino
            <input value={target} onChange={(event) => setTarget(event.target.value)} placeholder={selectedKind.hint} required />
            <span className="hint">{selectedKind.hint}</span>
          </label>
          <div className="dialog-actions">
            <button type="submit" className="btn primary" disabled={saving || !name.trim() || !target.trim()}>{saving ? 'Guardando…' : 'Agregar canal'}</button>
          </div>
        </form>
      </div>
    </div>
  );
}
