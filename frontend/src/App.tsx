import { FormEvent, useEffect, useState } from 'react';

type Device = { mac_address: string; ip_address: string | null; hostname: string | null; manufacturer: string | null; category: string; is_present: boolean };
type Site = { id: string; name: string; location: string; status: string; device_count: number; present_device_count: number; unknown_device_count: number; last_seen_at: string | null; internet_status: string; latency_ms: number | null; availability_percent: number; average_latency_ms: number | null; alerts: string[]; recent_events: PresenceEvent[]; devices: Device[] };
type Agent = { id: string; site_id: string; name: string; token: string };
type PresenceEvent = { id: number; mac_address: string; event_type: string; occurred_at: string };

const API = import.meta.env.VITE_API_URL ?? 'http://localhost:8000';
const categories = ['unknown', 'authorized', 'critical', 'guest'] as const;

async function request(path: string, options?: RequestInit) {
  const response = await fetch(`${API}${path}`, { headers: { 'Content-Type': 'application/json' }, ...options });
  if (!response.ok) throw new Error('No se pudo completar la operación');
  return response.json();
}

export default function App() {
  const [sites, setSites] = useState<Site[]>([]);
  const [error, setError] = useState('');
  const [showSetup, setShowSetup] = useState(false);
  const [setup, setSetup] = useState<{ site: Site; agent: Agent } | null>(null);
  const [name, setName] = useState('');
  const [location, setLocation] = useState('');

  const loadDashboard = () => request('/api/v1/dashboard').then((data) => { setSites(data); setError(''); }).catch((reason: Error) => setError(reason.message));
  useEffect(() => {
    void loadDashboard();
    const timer = window.setInterval(() => void loadDashboard(), 10000);
    return () => window.clearInterval(timer);
  }, []);

  const createSetup = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const site = await request('/api/v1/sites', { method: 'POST', body: JSON.stringify({ name, location }) });
      const agent = await request('/api/v1/agents', { method: 'POST', body: JSON.stringify({ site_id: site.id, name: 'Agente local', token: crypto.randomUUID() }) });
      setSetup({ site, agent });
      setShowSetup(false);
      await loadDashboard();
    } catch (reason) { setError((reason as Error).message); }
  };

  const updateDevice = async (siteId: string, device: Device, category: string) => {
    await request(`/api/v1/sites/${siteId}/devices/${device.mac_address}`, { method: 'PATCH', body: JSON.stringify({ category }) });
    await loadDashboard();
  };

  const devices = sites.reduce((total, site) => total + site.present_device_count, 0);
  const unknown = sites.reduce((total, site) => total + site.unknown_device_count, 0);
  const offline = sites.filter((site) => site.status === 'offline').length;

  return <main>
    <header><div><span className="eyebrow">CONTROL DE CONTINUIDAD</span><h1>Estado de tu red</h1><p>Inventario vivo y salud operativa por sede.</p></div><span className="pulse">● Sincronización activa</span></header>
    {error && <div className="error">{error}. Verifica que el backend esté ejecutándose.</div>}
    {setup && <section className="setup-result"><span className="eyebrow">SEDE CONFIGURADA</span><h2>{setup.site.name}</h2><p>Copia este comando en una terminal para iniciar el agente:</p><code>python agent\main.py --server http://localhost:8000 --agent-id {setup.agent.id} --token {setup.agent.token}</code><button onClick={() => navigator.clipboard.writeText(`python agent\\main.py --server http://localhost:8000 --agent-id ${setup.agent.id} --token ${setup.agent.token}`)}>Copiar comando</button></section>}
    <section className="metrics"><article><span>Sedes monitorizadas</span><strong>{sites.length}</strong></article><article><span>Dispositivos presentes</span><strong>{devices}</strong></article><article><span>Desconocidos</span><strong className={unknown ? 'warning' : ''}>{unknown}</strong></article><article><span>Sedes sin señal</span><strong className={offline ? 'danger' : ''}>{offline}</strong></article></section>
    <section className="section-heading"><div><span className="eyebrow">VISTA MULTI-SEDE</span><h2>Operación en tiempo real</h2></div><div className="actions"><button onClick={() => setShowSetup(true)}>+ Agregar sede</button><button onClick={() => void loadDashboard()}>Actualizar</button></div></section>
    {showSetup && <form className="setup-form" onSubmit={createSetup}><h3>Configurar nueva sede</h3><input placeholder="Nombre de la sede" value={name} onChange={(event) => setName(event.target.value)} required /><input placeholder="Ubicación (opcional)" value={location} onChange={(event) => setLocation(event.target.value)} /><div className="actions"><button type="button" onClick={() => setShowSetup(false)}>Cancelar</button><button type="submit">Crear sede</button></div></form>}
    <section className="sites">{sites.map((site) => <article className="site" key={site.id}><div className="site-top"><div><span className={`status ${site.status}`}>● {site.status === 'online' ? 'Agente en línea' : 'Sin señal'}</span><h3>{site.name}</h3><p>{site.location || 'Ubicación no configurada'}</p><p className={site.status === 'offline' || site.internet_status === 'down' ? 'danger' : ''}>{site.status === 'offline' ? 'Sin telemetría reciente' : site.internet_status === 'healthy' ? `Internet OK · ${site.latency_ms ?? '—'} ms` : site.internet_status === 'down' ? 'Internet sin conexión' : 'Internet aún no medido'}</p><p className="health-summary">Disponibilidad: {site.availability_percent}% · Promedio: {site.average_latency_ms ? `${site.average_latency_ms} ms` : '—'}</p></div><strong className="device-count">{site.present_device_count}<small> activos</small></strong></div>{site.alerts.length > 0 && <div className="alerts">{site.alerts.map((alert) => <span key={alert}>Alerta: {alert === 'unknown_devices' ? 'Equipo desconocido' : alert === 'critical_device' ? 'Equipo crítico presente' : 'Internet caído'}</span>)}</div>}{site.recent_events.length > 0 && <div className="events"><span className="eyebrow">ACTIVIDAD RECIENTE</span>{site.recent_events.slice(0, 3).map((event) => <span key={event.id}>{event.event_type === 'connected' ? 'Entró' : 'Salió'} · {event.mac_address} · {new Date(event.occurred_at).toLocaleTimeString()}</span>)}</div>}{site.devices.filter((device) => device.is_present).length > 0 && <div className="device-list"><span className="eyebrow">EQUIPOS ACTIVOS</span>{site.devices.filter((device) => device.is_present).map((device) => <label key={device.mac_address}>{device.hostname || device.mac_address}<select value={device.category} onChange={(event) => void updateDevice(site.id, device, event.target.value)}>{categories.map((category) => <option key={category} value={category}>{category}</option>)}</select></label>)}</div>}<div className="site-footer"><span>Inventario: {site.device_count}</span><span>Desconocidos: {site.unknown_device_count}</span><span>{site.last_seen_at ? new Date(site.last_seen_at).toLocaleTimeString() : 'Nunca sincronizada'}</span></div></article>)}</section>
    {!sites.length && !error && <div className="empty">Aún no hay sedes registradas. Agrega la primera para comenzar.</div>}
  </main>;
}
