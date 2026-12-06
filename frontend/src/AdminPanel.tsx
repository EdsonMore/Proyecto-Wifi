import { FormEvent, useEffect, useState } from 'react';
import { downloadCsv, request } from './api';
import { useEscape } from './useEscape';
import { ALERT_LABELS } from './AlertList';
import type { AlertEvent, AuditEvent, User } from './types';

type Tab = 'users' | 'audit' | 'alerts';

const dateTime = new Intl.DateTimeFormat('es-PE', { dateStyle: 'medium', timeStyle: 'short' });
const ACTION_LABELS: Record<string, string> = {
  'site.create': 'Sede creada',
  'site.update': 'Sede editada',
  'site.delete': 'Sede eliminada',
  'agent.create': 'Agente creado',
  'channel.create': 'Canal creado',
  'user.create': 'Usuario creado',
  'user.role': 'Rol cambiado',
  'user.activate': 'Usuario activado',
  'user.deactivate': 'Usuario desactivado',
  'alert.acknowledge': 'Alerta reconocida',
  'alert.reopen': 'Alerta reabierta',
};

export default function AdminPanel({ currentUserId, onClose, onError }: { currentUserId: string; onClose: () => void; onError: (message: string) => void }) {
  const [tab, setTab] = useState<Tab>('users');
  useEscape(onClose);

  return (
    <div className="overlay" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div className="dialog wide" role="dialog" aria-modal="true" aria-labelledby="admin-title">
        <div className="dialog-head">
          <h2 id="admin-title">Administración</h2>
          <button className="btn icon" aria-label="Cerrar" onClick={onClose}>×</button>
        </div>
        <nav className="tabs" aria-label="Secciones de administración">
          <button className={tab === 'users' ? 'tab active' : 'tab'} onClick={() => setTab('users')}>Usuarios</button>
          <button className={tab === 'audit' ? 'tab active' : 'tab'} onClick={() => setTab('audit')}>Auditoría</button>
          <button className={tab === 'alerts' ? 'tab active' : 'tab'} onClick={() => setTab('alerts')}>Historial de alertas</button>
        </nav>
        {tab === 'users' && <UsersTab currentUserId={currentUserId} onError={onError} />}
        {tab === 'audit' && <AuditTab onError={onError} />}
        {tab === 'alerts' && <AlertsTab onError={onError} />}
      </div>
    </div>
  );
}

function UsersTab({ currentUserId, onError }: { currentUserId: string; onError: (message: string) => void }) {
  const [users, setUsers] = useState<User[]>([]);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<'viewer' | 'admin'>('viewer');
  const [saving, setSaving] = useState(false);

  const load = () => request<User[]>('/api/v1/users').then(setUsers).catch((reason: Error) => onError(reason.message));
  useEffect(() => { void load(); }, []);

  const update = async (user: User, payload: Partial<Pick<User, 'role' | 'is_active'>>) => {
    try {
      await request(`/api/v1/users/${user.id}`, { method: 'PATCH', body: JSON.stringify(payload) });
      await load();
    } catch (reason) {
      onError((reason as Error).message);
    }
  };

  const create = async (event: FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await request('/api/v1/auth/users', { method: 'POST', body: JSON.stringify({ email, password, role }) });
      setEmail('');
      setPassword('');
      setRole('viewer');
      await load();
    } catch (reason) {
      onError((reason as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="admin-section">
      <table className="data-table" aria-label="Usuarios">
        <thead>
          <tr>
            <th scope="col">Correo</th>
            <th scope="col">Rol</th>
            <th scope="col">Estado</th>
            <th scope="col"><span className="sr-only">Acciones</span></th>
          </tr>
        </thead>
        <tbody>
          {users.map((user) => {
            const isSelf = user.id === currentUserId;
            return (
              <tr key={user.id}>
                <td>{user.email}{isSelf && <small className="muted"> · tú</small>}</td>
                <td>
                  <select aria-label={`Rol de ${user.email}`} value={user.role} disabled={isSelf} onChange={(event) => void update(user, { role: event.target.value as User['role'] })}>
                    <option value="viewer">Visor</option>
                    <option value="admin">Administrador</option>
                  </select>
                </td>
                <td><span className={`badge ${user.is_active ? 'ok' : 'offline'}`}>{user.is_active ? 'Activo' : 'Desactivado'}</span></td>
                <td className="actions">
                  {!isSelf && (
                    <button className="btn ghost small" onClick={() => void update(user, { is_active: !user.is_active })}>
                      {user.is_active ? 'Desactivar' : 'Reactivar'}
                    </button>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>

      <form className="inline-form" onSubmit={create} aria-label="Nuevo usuario">
        <h3>Nuevo usuario</h3>
        <label>
          Correo
          <input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
        </label>
        <label>
          Contraseña <span className="hint">mínimo 10 caracteres</span>
          <input type="password" value={password} minLength={10} onChange={(event) => setPassword(event.target.value)} required autoComplete="new-password" />
        </label>
        <label>
          Rol
          <select value={role} onChange={(event) => setRole(event.target.value as 'viewer' | 'admin')}>
            <option value="viewer">Visor (solo lectura)</option>
            <option value="admin">Administrador</option>
          </select>
        </label>
        <button type="submit" className="btn primary" disabled={saving || !email || password.length < 10}>{saving ? 'Creando…' : 'Crear usuario'}</button>
      </form>
    </div>
  );
}

function AuditTab({ onError }: { onError: (message: string) => void }) {
  const [events, setEvents] = useState<AuditEvent[] | null>(null);
  useEffect(() => {
    request<AuditEvent[]>('/api/v1/audit-events?limit=300').then(setEvents).catch((reason: Error) => onError(reason.message));
  }, []);
  if (!events) return <div className="skeleton" aria-label="Cargando auditoría" />;
  if (events.length === 0) return <p className="muted">Aún no hay acciones registradas.</p>;
  return (
    <div className="admin-section">
      <div className="section-actions">
        <button className="btn ghost small" onClick={() => void downloadCsv("/api/v1/audit-events/export.csv", "auditoria").catch((reason: Error) => onError(reason.message))}>Exportar CSV</button>
      </div>
      <table className="data-table" aria-label="Registro de auditoría">
        <thead>
          <tr>
            <th scope="col">Cuándo</th>
            <th scope="col">Quién</th>
            <th scope="col">Acción</th>
            <th scope="col">Detalle</th>
          </tr>
        </thead>
        <tbody>
          {events.map((event) => (
            <tr key={event.id}>
              <td><time dateTime={event.occurred_at}>{dateTime.format(new Date(event.occurred_at))}</time></td>
              <td>{event.actor_email}</td>
              <td><span className="chip">{ACTION_LABELS[event.action] ?? event.action}</span></td>
              <td>{event.summary}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function AlertsTab({ onError }: { onError: (message: string) => void }) {
  const [events, setEvents] = useState<AlertEvent[] | null>(null);
  useEffect(() => {
    request<AlertEvent[]>('/api/v1/alerts?limit=300').then(setEvents).catch((reason: Error) => onError(reason.message));
  }, []);
  if (!events) return <div className="skeleton" aria-label="Cargando alertas" />;
  if (events.length === 0) return <p className="muted">Aún no hay alertas registradas.</p>;
  return (
    <div className="admin-section">
      <table className="data-table" aria-label="Historial de alertas">
        <thead>
          <tr>
            <th scope="col">Cuándo</th>
            <th scope="col">Sede</th>
            <th scope="col">Evento</th>
            <th scope="col">Alerta</th>
          </tr>
        </thead>
        <tbody>
          {events.map((event) => (
            <tr key={event.id}>
              <td><time dateTime={event.occurred_at}>{dateTime.format(new Date(event.occurred_at))}</time></td>
              <td>{event.site_name}</td>
              <td><span className={`badge ${event.transition === 'raised' ? 'critical' : 'ok'}`}>{event.transition === 'raised' ? 'Apareció' : 'Resuelta'}</span></td>
              <td>{ALERT_LABELS[event.alert] ?? event.alert}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
