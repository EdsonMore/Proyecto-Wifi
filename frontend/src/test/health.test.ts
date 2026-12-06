import { describe, expect, it } from 'vitest';
import { activeAlerts, siteHealth, summarize } from '../health';
import { makeSite } from './fixtures';

describe('siteHealth', () => {
  it('marks a healthy site as ok', () => {
    expect(siteHealth(makeSite())).toBe('ok');
  });

  it('marks a silent site as offline even if it had alerts', () => {
    expect(siteHealth(makeSite({ status: 'offline', alerts: ['internet_down'] }))).toBe('offline');
  });

  it('marks a site with internet down as critical', () => {
    expect(siteHealth(makeSite({ internet_status: 'down', alerts: ['internet_down'] }))).toBe('critical');
  });

  it('marks a site with a critical device as critical', () => {
    expect(siteHealth(makeSite({ alerts: ['critical_device'] }))).toBe('critical');
  });

  it('marks a degraded site as warning', () => {
    expect(siteHealth(makeSite({ status: 'degraded' }))).toBe('warning');
  });

  it('ignores acknowledged alerts so the site returns to ok', () => {
    const site = makeSite({ alerts: ['unknown_devices'], acknowledged_alerts: ['unknown_devices'] });
    expect(activeAlerts(site)).toEqual([]);
    expect(siteHealth(site)).toBe('ok');
  });

  it('still warns while an alert is open', () => {
    const site = makeSite({ alerts: ['unknown_devices', 'unusual_arrival'], acknowledged_alerts: ['unknown_devices'] });
    expect(activeAlerts(site)).toEqual(['unusual_arrival']);
    expect(siteHealth(site)).toBe('warning');
  });
});

describe('summarize', () => {
  it('produces the global headline the panel shows', () => {
    const summary = summarize([
      makeSite({ id: 'a' }),
      makeSite({ id: 'b' }),
      makeSite({ id: 'c', alerts: ['unknown_devices'] }),
      makeSite({ id: 'd', status: 'offline' }),
    ]);
    expect(summary.headline).toBe('2 de 4 sedes operativas');
    expect(summary.counts).toEqual({ ok: 2, warning: 1, critical: 0, offline: 1 });
    expect(summary.tone).toBe('danger');
  });

  it('reports an empty state without sites', () => {
    expect(summarize([]).headline).toBe('Sin sedes registradas');
  });

  it('keeps tone ok when every site is healthy', () => {
    expect(summarize([makeSite()]).tone).toBe('ok');
  });
});
