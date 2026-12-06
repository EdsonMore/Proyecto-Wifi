import { summarize } from './health';
import type { Site } from './types';

export default function HealthBar({ sites }: { sites: Site[] }) {
  if (sites.length === 0) return null;
  const summary = summarize(sites);
  return (
    <section className={`health-bar ${summary.tone}`} aria-label="Salud global de la red" aria-live="polite">
      <strong>{summary.headline}</strong>
      <ul>
        <li><span className="health-dot ok" aria-hidden="true" /> {summary.counts.ok} operativas</li>
        <li><span className="health-dot warning" aria-hidden="true" /> {summary.counts.warning} en atención</li>
        <li><span className="health-dot critical" aria-hidden="true" /> {summary.counts.critical} críticas</li>
        <li><span className="health-dot offline" aria-hidden="true" /> {summary.counts.offline} sin señal</li>
      </ul>
    </section>
  );
}
