import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { api, getToken } from '../api/client';
import { appBase } from '../ui/Qr';
import { Chip, Drawer } from '../ui/kit';

type SourceStatus = 'live' | 'mock' | 'down' | 'simulated' | 'needs_key' | 'adapter';
interface Stats { mode: 'mock' | 'live'; base: string; calls: number; p50: number | null; p95: number | null; jitterMs: number | null; successRate: number | null; state: 'ok' | 'degraded' | 'down'; lastError: string | null; lastOk: string | null }
interface Source { id: string; name: string; provider: string; role: string; status: SourceStatus; note: string; stats: Stats | null }
interface Probe { ok: boolean; ms: number; error?: string; result?: unknown }
const TONE: Record<SourceStatus, 'ok' | 'warn' | 'info' | 'neutral' | 'block'> = { live: 'ok', mock: 'info', down: 'block', simulated: 'warn', needs_key: 'warn', adapter: 'neutral' };
const LABEL: Record<SourceStatus, string> = { live: 'live', mock: 'dummy API', down: 'down · fallback', simulated: 'simulated', needs_key: 'needs key', adapter: 'adapter only' };

/** Status of every external API as the product's own client sees it: mode, latency, jitter, success rate, circuit state. */
export default function SourcesDrawer({ onClose }: { onClose: () => void }) {
  const q = useQuery({ queryKey: ['sources'], queryFn: () => api<Source[]>('/sources'), refetchInterval: 5000 });
  const hub = appBase().replace(/:\d+$/, ':9000');
  return (
    <Drawer title="Data sources & APIs" onClose={onClose} footer={<button className="btn" onClick={() => q.refetch()} disabled={q.isFetching}>{q.isFetching ? 'Checking…' : 'Refresh'}</button>}>
      <div className="stack">
        <p className="small muted">Each external API goes through one client with a timeout, retries, a circuit breaker and a last-good cache, so a slow or failed provider never stops the plant. "Dummy API" means the provider is served by the local hub on port 9000 in the real format; set the real URL and key in the server's .env to go live.</p>
        <div className="row small" style={{ gap: 12, flexWrap: 'wrap' }}>
          <a href={`${hub}/_admin`} target="_blank" rel="noreferrer">External-API control room (outages, slowdowns)</a>
          <a href={`${hub}/_whatsapp`} target="_blank" rel="noreferrer">WhatsApp simulator</a>
        </div>
        {q.isLoading && <div className="card">Checking sources…</div>}
        {q.error && <div className="banner block">Could not reach the API: {(q.error as Error).message}</div>}
        {q.data?.map((r) => <SourceCard key={r.id} r={r} />)}
        <ApiLinks />
      </div>
    </Drawer>
  );
}

function SourceCard({ r }: { r: Source }) {
  const qc = useQueryClient();
  const [res, setRes] = useState<Probe | null>(null);
  const test = useMutation({ mutationFn: () => api<Probe>(`/integrations/${r.id}/probe`, { method: 'POST' }), onSuccess: (d) => { setRes(d); qc.invalidateQueries({ queryKey: ['sources'] }); }, onError: (e) => setRes({ ok: false, ms: 0, error: (e as Error).message }) });
  const s = r.stats;
  const ms = (v: number | null) => (v == null ? '–' : `${v} ms`);
  return (
    <div className="card stack-sm" style={{ boxShadow: 'none' }}>
      <div className="row-between"><strong>{r.name}</strong><Chip tone={TONE[r.status] ?? 'neutral'}>{LABEL[r.status] ?? r.status}</Chip></div>
      <span className="xs muted">{r.provider}</span>
      <span className="small">{r.role}</span>
      {s && (
        <div className="xs" style={{ display: 'grid', gridTemplateColumns: 'repeat(5, auto)', gap: '2px 12px' }}>
          <span className="muted">calls</span><span className="muted">p50</span><span className="muted">p95</span><span className="muted">jitter</span><span className="muted">success</span>
          <span>{s.calls}</span><span>{ms(s.p50)}</span><span>{ms(s.p95)}</span><span>{ms(s.jitterMs)}</span><span>{s.successRate == null ? '–' : `${Math.round(s.successRate * 1000) / 10}%`}</span>
        </div>
      )}
      {r.note && <span className="xs muted" style={{ wordBreak: 'break-all' }}>{r.note}</span>}
      {s && <div className="row-between xs"><span className="muted">{s.lastOk ? `last good answer ${new Date(s.lastOk).toLocaleTimeString()}` : 'no answer yet'}</span>
        <button className="btn sm" onClick={() => test.mutate()} disabled={test.isPending}>{test.isPending ? 'Testing…' : 'Test now'}</button></div>}
      {res && <div className={`banner ${res.ok ? 'ok' : 'warn'} xs`}>{res.ok ? `Answered in ${res.ms} ms.` : `Failed after ${res.ms} ms: ${res.error ?? 'fallback used'}`}</div>}
    </div>
  );
}

/** Where every API is, as links that open on this computer or a phone on the same Wi-Fi. */
function ApiLinks() {
  const base = appBase();
  const dev = base.replace(/:5173$/, ':5174');
  const t = encodeURIComponent(getToken());
  const a = (href: string, label: string, note: string) => (
    <div key={href} className="row-between small" style={{ borderTop: '1px solid var(--border)', padding: '6px 0', gap: 8, flexWrap: 'nowrap' }}>
      <span><a href={href} target="_blank" rel="noreferrer">{label}</a><br /><span className="xs muted">{note}</span></span>
    </div>
  );
  return (
    <div className="card stack-sm" style={{ boxShadow: 'none' }}>
      <strong>APIs & endpoints</strong>
      <span className="xs muted">Product API (signed in as you; JSON in the browser)</span>
      {a(`${base}/docs`, 'API docs (Swagger)', `${base}/docs · all 100+ endpoints; use Authorize with your token`)}
      {a(`${base}/api/v1/sensors?token=${t}`, 'Sensors & CO₂ analysers', 'GET /api/v1/sensors')}
      {a(`${base}/api/v1/sensors/co2_air?token=${t}`, 'One sensor with 4 h history', 'GET /api/v1/sensors/{id}')}
      {a(`${base}/api/v1/live/state?token=${t}`, 'Live plant snapshot', 'GET /api/v1/live/state')}
      {a(`${base}/api/v1/energy/twin?token=${t}`, 'EMS vs naive twin', 'GET /api/v1/energy/twin')}
      {a(`${base}/api/v1/energy/decisions?token=${t}`, 'EMS decision log', 'GET /api/v1/energy/decisions')}
      {a(`${base}/api/v1/energy/market?token=${t}`, 'Market today (96 blocks)', 'GET /api/v1/energy/market')}
      {a(`${base}/api/v1/emissions/summary?token=${t}`, 'Emissions, last 12 months', 'GET /api/v1/emissions/summary')}
      {a(`${base}/api/v1/passports?token=${t}`, 'Part passports', 'GET /api/v1/passports')}
      {a(`${base}/api/v1/documents?token=${t}`, 'Photos from phones', 'GET /api/v1/documents')}
      {a(`${base}/api/v1/stream?token=${t}`, 'Live event stream (SSE)', 'GET /api/v1/stream')}
      <span className="xs muted" style={{ marginTop: 6 }}>Field devices (simulated hardware, no login)</span>
      {a(`${dev}/#/devices`, 'Device pages', 'one page per meter / analyser: watch, override, take offline')}
      {a(`${dev}/sim/devices`, 'Device API: all devices', 'GET /sim/devices')}
      {a(`${dev}/sim/devices/co2_air`, 'Device API: one device', 'GET /sim/devices/{id} · POST …/override · POST …/online')}
      {a(`${dev}/sim/docs`, 'Device API docs (Swagger)', `${dev}/sim/docs`)}
      <button className="btn sm" onClick={() => { const t = getToken(); if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(t).then(() => alert('Token copied. In /docs click Authorize → bearerAuth and paste it.'), () => prompt('Copy this token:', t)); else prompt('Copy this token, then in /docs click Authorize → bearerAuth and paste it:', t); }}>Copy my token</button>
    </div>
  );
}
