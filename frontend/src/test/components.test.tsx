import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AlertList from '../AlertList';
import HealthBar from '../HealthBar';
import HistoryChart, { trend } from '../HistoryChart';
import { makeSite } from './fixtures';

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('HealthBar', () => {
  it('shows the global headline and per-state counts', () => {
    render(<HealthBar sites={[makeSite({ id: 'a' }), makeSite({ id: 'b', status: 'offline' })]} />);
    expect(screen.getByText('1 de 2 sedes operativas')).toBeInTheDocument();
    expect(screen.getByText('1 sin señal')).toBeInTheDocument();
  });

  it('renders nothing without sites', () => {
    const { container } = render(<HealthBar sites={[]} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe('AlertList', () => {
  beforeEach(() => {
    sessionStorage.setItem('continuidad.session', 'token');
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('lets an admin acknowledge an open alert', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({ site_id: 'site-1', alert: 'internet_down' }));
    const onChanged = vi.fn();
    render(<AlertList site={makeSite({ alerts: ['internet_down'] })} isAdmin onChanged={onChanged} onError={vi.fn()} />);

    await userEvent.click(screen.getByRole('button', { name: 'Reconocer' }));

    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0];
    expect(String(url)).toContain('/api/v1/sites/site-1/alerts/internet_down/ack');
    expect(init?.method).toBe('POST');
  });

  it('shows acknowledged alerts with a reopen action', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(null, { status: 204 }));
    render(<AlertList site={makeSite({ alerts: ['unknown_devices'], acknowledged_alerts: ['unknown_devices'] })} isAdmin onChanged={vi.fn()} onError={vi.fn()} />);

    const acknowledged = screen.getByRole('list', { name: 'Alertas reconocidas' });
    await userEvent.click(within(acknowledged).getByRole('button', { name: 'Reabrir' }));

    expect(fetchMock.mock.calls[0][1]?.method).toBe('DELETE');
  });

  it('hides action buttons from viewers', () => {
    render(<AlertList site={makeSite({ alerts: ['internet_down'] })} isAdmin={false} onChanged={vi.fn()} onError={vi.fn()} />);
    expect(screen.getByText('Internet sin conexión')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Reconocer' })).not.toBeInTheDocument();
  });

  it('renders nothing when the site has no alerts', () => {
    const { container } = render(<AlertList site={makeSite()} isAdmin onChanged={vi.fn()} onError={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe('HistoryChart', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('draws availability bars from the history endpoint', async () => {
    sessionStorage.setItem('continuidad.session', 'token');
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse([
        { bucket: '2026-12-06T10:00:00Z', availability_percent: 100, average_latency_ms: 20, samples: 6 },
        { bucket: '2026-12-06T11:00:00Z', availability_percent: 50, average_latency_ms: null, samples: 2 },
      ]),
    );
    render(<HistoryChart siteId="site-1" />);

    expect(await screen.findByRole('img', { name: 'Disponibilidad y latencia' })).toBeInTheDocument();
    expect(screen.getByText(/Tendencia a la baja/)).toBeInTheDocument();
  });

  it('switches to the 7-day range', async () => {
    sessionStorage.setItem('continuidad.session', 'token');
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse([]));
    render(<HistoryChart siteId="site-1" />);
    await screen.findByText('Aún no hay mediciones en este rango.');

    await userEvent.click(screen.getByRole('button', { name: '7d' }));

    await waitFor(() => expect(String(fetchMock.mock.calls[fetchMock.mock.calls.length - 1][0])).toContain('range=7d'));
  });

  it('computes the trend direction from the first and second half', () => {
    const point = (availability_percent: number) => ({ bucket: '', availability_percent, average_latency_ms: null, samples: 1 });
    expect(trend([point(100), point(100), point(100), point(100)])).toBe('flat');
    expect(trend([point(50), point(50), point(100), point(100)])).toBe('up');
    expect(trend([point(100), point(100), point(50), point(50)])).toBe('down');
    expect(trend([point(100)])).toBeNull();
  });
});
