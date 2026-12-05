import { FormEvent, useEffect, useMemo, useState } from 'react';

type Device = { mac_address: string; ip_address: string | null; hostname: string | null; manufacturer: string | null; category: string; is_present: boolean };
type PresenceEvent = { id: number; mac_address: string; event_type: string; occurred_at: string };
type Site = {
  id: string;
  name: string;
  location: string;
  status: 'online' | 'degraded' | 'offline';
  device_count: number;
  present_device_count: number;
  unknown_device_count: number;
  last_seen_at: string | null;
  internet_status: 'healthy' | 'down' | 'unknown' | string;
  latency_ms: number | null;
  availability_percent: number;
  average_latency_ms: number | null;
  alerts: string[];
  recent_events: PresenceEvent[];
  devices: Device[];
};
type Agent = { id: string; site_id: string; name: string; token: string };

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';
const REFRESH_MS = 10000;
const CATEGORIES = [
  { value: 'unknown', label: 'Desconocido' },
  { value: 'authorized', label: 'Autorizado' },
  { value: 'critical', label: 'Crítico' },
  { value: 'guest', label: 'Invitado' },
] as const;
const ALERT_LABELS: Record<string, string> = {
  unknown_devices: 'Equipo desconocido conectado',
  critical_device: 'Equipo crítico presente',
  internet_down: 'Internet sin conexión',
};

async function request<T = unknown>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API}${path}`, { headers: { 'Content-Type': 'application/json' }, ...options });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail?.message ?? 'No se pudo completar la operación');
  }
  return response.json() as Promise<T>;
}

function formatTime(value: string | null) {
  return value ? new Date(value).toLocaleTimeString('es-PE', { hour: '2-digit', minute: '2-digit', second: '2-digit' }) : 'Sin datos';
}

function siteHealth(site: Site): 'critical' | 'warning' | 'ok' | 'offline' {
  if (site.status === 'offline') return 'offline';
  if (site.internet_status === 'down' || site.alerts.includes('critical_device')) return 'critical';
  if (site.status === 'degraded' || site.alerts.length > 0) return 'warning';
  return 'ok';
}

const HEALTH_LABEL = { ok: 'Operativa', warning: 'Atención', critical: 'Crítica', offline: 'Sin señal' } as const;

export default function App() {
  const [sites, setSites] = useState<Site[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [lastSync, setLastSync] = useState<Date | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [setup, setSetup] = useState<{ site: Site; agent: Agent } | null>(null);
  const [copied, setCopied] = useState(false);

  const loadDashboard = () =>
    request<Site[]>('/api/v1/dashboard')
      .then((data) => {
        setSites(data);
        setError('');
        setLastSync(new Date());
      })
      .catch((reason: Error) => setError(reason.message))
      .finally(() => setLoading(false));

  useEffect(() => {
    void loadDashboard();
    const timer = window.setInterval(() => void loadDashboard(), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, []);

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

  const updateDevice = async (siteId: string, device: Device, category: string) => {
    try {
      await request(`/api/v1/sites/${siteId}/devices/${device.mac_address}`, { method: 'PATCH', body: JSON.stringify({ category }) });
      await loadDashboard();
    } catch (reason) {
      setError((reason as Error).message);
    }
  };

  const copyCommand = async (agent: Agent) => {
    await navigator.clipboard.writeText(`python agent\\main.py --server ${API} --agent-id ${agent.id} --token ${agent.token}`);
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
        </nav>
        <div className="sidebar-foot">
          <span className={`live-dot ${error ? 'is-error' : ''}`} />
          <span>{error ? 'Sin conexión con el servidor' : lastSync ? `Actualizado ${formatTime(lastSync.toISOString())}` : 'Conectando…'}</span>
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
            <button className="btn primary" onClick={() => setShowCreate(true)}>Nueva sede</button>
          </div>
        </header>

        {error && (
          <div className="banner error" role="alert">
            <strong>No se pudo cargar el panel.</strong> {error}. Verifica que el backend esté activo en {API}.
          </div>
        )}

        {setup && (
          <section className="banner success" aria-live="polite">
            <div>
              <strong>Sede “{setup.site.name}” creada.</strong>
              <p>Ejecuta este comando en el equipo de la sede para iniciar el agente.</p>
              <code>python agent\main.py --server {API} --agent-id {setup.agent.id} --token {setup.agent.token}</code>
            </div>
            <div className="banner-actions">
              <button className="btn ghost" onClick={() => void copyCommand(setup.agent)}>{copied ? 'Copiado' : 'Copiar comando'}</button>
              <button className="btn icon" aria-label="Cerrar" onClick={() => setSetup(null)}>×</button>
            </div>
          </section>
        )}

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
            <p>Cada sede recibe un agente local que reporta dispositivos, Internet y latencia. Tarda menos de un minuto.</p>
            <button className="btn primary" onClick={() => setShowCreate(true)}>Nueva sede</button>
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
                      <small>{site.location || 'Ubicación no configurada'}</small>
                    </span>
                    <span className={`badge ${health}`}>{HEALTH_LABEL[health]}</span>
                  </button>
                );
              })}
            </section>

            {selected && <SiteDetail site={selected} onCategoryChange={updateDevice} />}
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

function SiteDetail({ site, onCategoryChange }: { site: Site; onCategoryChange: (siteId: string, device: Device, category: string) => void }) {
  const health = siteHealth(site);
  const activeDevices = site.devices.filter((device) => device.is_present);
  return (
    <section className="site-detail" aria-label={`Detalle de ${site.name}`}>
      <header className="detail-header">
        <div>
          <h2>{site.name}</h2>
          <p>{site.location || 'Ubicación no configurada'} · Última señal {formatTime(site.last_seen_at)}</p>
        </div>
        <span className={`badge ${health}`}>{HEALTH_LABEL[health]}</span>
      </header>

      {site.alerts.length > 0 && (
        <ul className="alert-list" aria-label="Alertas activas">
          {site.alerts.map((alert) => <li key={alert}>{ALERT_LABELS[alert] ?? alert}</li>)}
        </ul>
      )}

      <div className="detail-grid">
        <div className="stat">
          <span>Internet</span>
          <strong className={site.internet_status === 'down' ? 'danger' : ''}>
            {site.internet_status === 'healthy' ? 'Operativo' : site.internet_status === 'down' ? 'Sin conexión' : 'Sin medir'}
          </strong>
        </div>
        <div className="stat">
          <span>Latencia</span>
          <strong>{site.latency_ms !== null ? `${site.latency_ms} ms` : '—'}</strong>
        </div>
        <div className="stat">
          <span>Disponibilidad</span>
          <strong>{site.availability_percent}%</strong>
        </div>
        <div className="stat">
          <span>Latencia promedio</span>
          <strong>{site.average_latency_ms !== null ? `${site.average_latency_ms} ms` : '—'}</strong>
        </div>
      </div>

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
                    <small>{device.ip_address ?? '—'} · {device.mac_address}</small>
                  </div>
                  <select
                    aria-label={`Categoría de ${device.mac_address}`}
                    value={device.category}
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
                  <time>{formatTime(event.occurred_at)}</time>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </section>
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
