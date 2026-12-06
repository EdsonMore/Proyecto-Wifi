import { useEffect, useState } from 'react';
import { request } from './api';
import type { HistoryPoint } from './types';

type Range = '24h' | '7d';
const RANGE_LABEL: Record<Range, string> = { '24h': 'Últimas 24 h', '7d': 'Últimos 7 días' };
const timeFormat = new Intl.DateTimeFormat('es-PE', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });

export function trend(points: HistoryPoint[]): 'up' | 'down' | 'flat' | null {
  if (points.length < 2) return null;
  const half = Math.floor(points.length / 2);
  const avg = (items: HistoryPoint[]) => items.reduce((sum, item) => sum + item.availability_percent, 0) / items.length;
  const delta = avg(points.slice(half)) - avg(points.slice(0, half));
  if (Math.abs(delta) < 0.5) return 'flat';
  return delta > 0 ? 'up' : 'down';
}

export default function HistoryChart({ siteId }: { siteId: string }) {
  const [range, setRange] = useState<Range>('24h');
  const [points, setPoints] = useState<HistoryPoint[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    setPoints(null);
    setError('');
    request<HistoryPoint[]>(`/api/v1/sites/${siteId}/history?range=${range}`)
      .then(setPoints)
      .catch((reason: Error) => setError(reason.message));
  }, [siteId, range]);

  const width = 560;
  const height = 160;
  const pad = 24;
  const innerWidth = width - pad * 2;
  const innerHeight = height - pad * 2;
  const latencies = (points ?? []).map((point) => point.average_latency_ms).filter((value): value is number => value !== null);
  const maxLatency = Math.max(300, ...latencies);
  const x = (index: number) => pad + (points!.length <= 1 ? innerWidth / 2 : (index / (points!.length - 1)) * innerWidth);
  const yAvail = (value: number) => pad + innerHeight - (value / 100) * innerHeight;
  const yLatency = (value: number) => pad + innerHeight - (value / maxLatency) * innerHeight;
  const latencyPath = points
    ?.map((point, index) => (point.average_latency_ms === null ? null : `${index === 0 ? 'M' : 'L'}${x(index)},${yLatency(point.average_latency_ms)}`))
    .filter(Boolean)
    .join(' ');
  const direction = points ? trend(points) : null;

  return (
    <section className="history" aria-label="Historial de disponibilidad y latencia">
      <header className="history-head">
        <div>
          <h3>Historial</h3>
          <p className="muted">
            {RANGE_LABEL[range]}
            {direction === 'up' && <span className="trend ok"> · Tendencia al alza</span>}
            {direction === 'down' && <span className="trend critical"> · Tendencia a la baja</span>}
            {direction === 'flat' && <span className="trend"> · Estable</span>}
          </p>
        </div>
        <div className="segmented" role="group" aria-label="Rango">
          {(Object.keys(RANGE_LABEL) as Range[]).map((value) => (
            <button key={value} className={range === value ? 'active' : ''} aria-pressed={range === value} onClick={() => setRange(value)}>
              {value}
            </button>
          ))}
        </div>
      </header>

      {error && <p className="form-error" role="alert">{error}</p>}
      {!error && !points && <div className="skeleton" aria-label="Cargando historial" />}
      {points && points.length === 0 && <p className="muted">Aún no hay mediciones en este rango.</p>}
      {points && points.length > 0 && (
        <>
          <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Disponibilidad y latencia">
            <line x1={pad} x2={width - pad} y1={yAvail(100)} y2={yAvail(100)} className="grid-line" />
            <line x1={pad} x2={width - pad} y1={yAvail(0)} y2={yAvail(0)} className="grid-line" />
            {points.map((point, index) => (
              <rect
                key={point.bucket}
                x={x(index) - 10}
                y={yAvail(point.availability_percent)}
                width={20}
                height={Math.max(2, yAvail(0) - yAvail(point.availability_percent))}
                rx={3}
                className={point.availability_percent >= 99 ? 'bar ok' : point.availability_percent >= 90 ? 'bar warning' : 'bar critical'}
              >
                <title>{`${timeFormat.format(new Date(point.bucket))}: ${point.availability_percent}% disponible · ${point.samples} muestras`}</title>
              </rect>
            ))}
            {latencyPath && <path d={latencyPath} className="latency-line" />}
          </svg>
          <div className="history-axis">
            <span>{timeFormat.format(new Date(points[0].bucket))}</span>
            <span>{timeFormat.format(new Date(points[points.length - 1].bucket))}</span>
          </div>
          <ul className="map-legend">
            <li><span className="legend-dot ok" /> Disponibilidad (barras)</li>
            <li><span className="legend-dot" /> Latencia promedio (línea)</li>
          </ul>
        </>
      )}
    </section>
  );
}
