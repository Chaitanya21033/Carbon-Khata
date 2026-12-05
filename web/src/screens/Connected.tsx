import { useState, type ReactNode } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { fmt } from '../domain/util';
import { Icon } from '../ui/Icon';
import { Chip, PageHead } from '../ui/kit';

/* Connected services: product features built on the second wave of external APIs. Each card names its provider and
   whether the answer came from the live service or the local dummy API; a provider failure shows the reason. */

type J = Record<string, any>; // provider payloads differ per card
const src = (s?: string) => (s === 'live' ? <Chip tone="ok">live</Chip> : s === 'mock' ? <Chip tone="info">dummy API</Chip> : s ? <Chip tone="warn">{s}</Chip> : null);

function Card({ title, provider, source, children, span }: { title: string; provider: string; source?: string; children: ReactNode; span?: boolean }) {
  return (
    <div className={`card stack-sm${span ? ' span2' : ''}`}>
      <div className="row-between" style={{ alignItems: 'flex-start' }}><div><h3>{title}</h3><span className="xs muted">{provider}</span></div>{src(source)}</div>
      {children}
    </div>
  );
}

function useGet(path: string, enabled = true) {
  return useQuery({ queryKey: ['connected', path], queryFn: () => api<J>(path), enabled, retry: false, staleTime: 60_000 });
}

function Err({ e }: { e: unknown }) {
  return e ? <div className="banner warn xs"><Icon name="alert" />{(e as Error).message}</div> : null;
}

function Bar({ v, max, color = 'var(--c4)' }: { v: number; max: number; color?: string }) {
  return <div style={{ background: 'var(--surface-2, #eef1f4)', borderRadius: 4, height: 8, flex: 1 }}><div style={{ width: `${Math.min(100, (v / (max || 1)) * 100)}%`, height: 8, borderRadius: 4, background: color }} /></div>;
}

/* ---------------- receipts without typing ---------------- */
function EwayBills() {
  const qc = useQueryClient();
  const q = useGet('/connected/ewaybills');
  const imp = useMutation({ mutationFn: () => api<J>('/connected/ewaybills/import', { method: 'POST', body: {} }), onSuccess: () => qc.invalidateQueries({ queryKey: ['connected', '/connected/ewaybills'] }) });
  const bills: J[] = q.data?.bills ?? [];
  return (
    <Card title="Steel receipts from e-way bills" provider="GST e-way bill system via a GSP · checked every 5 min" source={q.data?.source} span>
      <p className="small muted">Suppliers already file an e-way bill for every truck of steel. CarbonKhata reads them against this plant's GSTIN ({q.data?.gstin ?? '…'}) and posts each as an HR-sheet receipt, so nobody types it. One bill posts once.</p>
      {q.isLoading && <span className="small">Reading today's e-way bills…</span>}
      <Err e={q.error} />
      {bills.length === 0 && q.data && <span className="small muted">No inbound e-way bills today.</span>}
      {bills.map((b) => (
        <div key={b.ewbNo} className="row-between small" style={{ borderTop: '1px solid var(--border)', paddingTop: 6, gap: 8 }}>
          <span><strong>EWB {b.ewbNo}</strong> · {b.supplier}<br /><span className="xs muted">{b.item} · HSN {b.hsn} · {b.vehicle} · {b.km} km · ₹{fmt(b.valueInr, 0)}</span></span>
          <span style={{ textAlign: 'right' }}><strong>{b.qtyT} t</strong><br />{b.imported ? <Chip tone="ok">in ledger</Chip> : <Chip tone="neutral">new</Chip>}</span>
        </div>
      ))}
      <div className="row" style={{ gap: 8 }}>
        <button className="btn sm" onClick={() => imp.mutate()} disabled={imp.isPending || !bills.length}>{imp.isPending ? 'Importing…' : 'Import now'}</button>
        {imp.data && <span className="xs">Posted {imp.data.posted}, held for review {imp.data.held}, already in ledger {imp.data.alreadyImported}.</span>}
      </div>
      <Err e={imp.error} />
    </Card>
  );
}

function Upload({ label, accept, onFile, busy }: { label: string; accept: string; onFile: (f: File) => void; busy: boolean }) {
  return (
    <label className="btn sm" style={{ cursor: 'pointer' }}>
      <Icon name="upload" size={16} />{busy ? 'Working…' : label}
      <input type="file" accept={accept} hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ''; }} />
    </label>
  );
}

function VoiceNote() {
  const [post, setPost] = useState(false);
  const m = useMutation({ mutationFn: (f: File) => { const fd = new FormData(); fd.append('file', f); fd.append('post', String(post)); return api<J>('/connected/voice-note', { method: 'POST', body: fd }); } });
  return (
    <Card title="Hindi voice notes" provider="Bhashini: speech to text + translation" source={m.data?.source}>
      <p className="small muted">An operator says the entry in Hindi (also works as a WhatsApp voice note). It becomes a register entry with the usual checks.</p>
      <div className="row" style={{ gap: 8 }}><Upload label="Upload a voice note" accept="audio/*" busy={m.isPending} onFile={(f) => m.mutate(f)} />
        <label className="xs row" style={{ gap: 4 }}><input type="checkbox" checked={post} onChange={(e) => setPost(e.target.checked)} />post it</label></div>
      {m.data && <div className="small stack-sm"><span>Heard: <strong lang="hi">{m.data.hindi}</strong></span><span className="muted">English: {m.data.english}</span>
        {m.data.parsed ? <span>Entry: <strong>{m.data.parsed.registerId} {m.data.parsed.qty}</strong>{m.data.parsed.docRef ? ` · slip ${m.data.parsed.docRef}` : ''}{m.data.ledger ? <> · <Chip tone={m.data.ledger.result === 'held' ? 'warn' : 'ok'}>{m.data.ledger.result}</Chip></> : ''}</span> : <span className="muted">No register and quantity recognised.</span>}</div>}
      <Err e={m.error} />
    </Card>
  );
}

function Certificate() {
  const m = useMutation({ mutationFn: (f: File) => { const fd = new FormData(); fd.append('file', f); return api<J>('/connected/certificate', { method: 'POST', body: fd }); } });
  const fields: [string, J][] = Object.entries(m.data?.fields ?? {});
  return (
    <Card title="Mill test certificates" provider="Google Document AI (form parser)" source={m.data?.source}>
      <p className="small muted">Upload the supplier's certificate. The heat number, grade, weight and chemistry go to the steel passport; low-confidence fields are flagged.</p>
      <Upload label="Read a certificate" accept="application/pdf,image/*" busy={m.isPending} onFile={(f) => m.mutate(f)} />
      {fields.length > 0 && <table className="xs" style={{ width: '100%' }}><tbody>{fields.map(([k, v]) => (
        <tr key={k}><td className="muted">{k.replace(/_/g, ' ')}</td><td><strong>{v.value}</strong></td><td>{(v.confidence ?? 1) < 0.9 ? <Chip tone="warn">check</Chip> : <span className="muted">{Math.round((v.confidence ?? 1) * 100)}%</span>}</td></tr>))}</tbody></table>}
      <Err e={m.error} />
    </Card>
  );
}

function MeterPhoto() {
  const m = useMutation({ mutationFn: (f: File) => { const fd = new FormData(); fd.append('file', f); return api<J>('/connected/meter-photo', { method: 'POST', body: fd }); } });
  return (
    <Card title="Meter photo reader" provider="Claude vision (Messages API) · for plants without a smart meter" source={m.data?.source}>
      <p className="small muted">Fallback when no smart meter is connected: a photo of the meter's display gives the cumulative kWh register. It is a suggestion; nothing posts without a person.</p>
      <Upload label="Read a meter photo" accept="image/*" busy={m.isPending} onFile={(f) => m.mutate(f)} />
      {m.data && <span className="small">Reading <strong>{fmt(m.data.reading, 1)} {m.data.unit}</strong> · {m.data.register} · confidence {Math.round((m.data.confidence ?? 0) * 100)}%</span>}
      <Err e={m.error} />
    </Card>
  );
}

/* ---------------- energy and grid ---------------- */
function SolarCompare() {
  const q = useGet('/connected/solar-forecast');
  const d = q.data;
  const max = d ? Math.max(d.p90Kwh ?? 0, d.openMeteoKwh ?? 0) : 1;
  return (
    <Card title="Second solar forecast" provider="Solcast rooftop (P10 / P50 / P90) vs Open-Meteo" source={d?.source}>
      <Err e={q.error} />{d?.error && <div className="banner warn xs">{d.error}</div>}
      {d && !d.error && <div className="stack-sm small">
        {([['Solcast P10', d.p10Kwh, 'var(--c3, #9aa5b1)'], ['Solcast P50', d.p50Kwh, 'var(--c4)'], ['Solcast P90', d.p90Kwh, 'var(--c2, #6c8ebf)'], ['Open-Meteo (EMS)', d.openMeteoKwh, 'var(--primary)']] as [string, number, string][]).map(([l, v, c]) => (
          <div key={l} className="row" style={{ gap: 8, flexWrap: 'nowrap' }}><span style={{ width: 120 }}>{l}</span><Bar v={v ?? 0} max={max} color={c} /><strong style={{ width: 80, textAlign: 'right' }}>{fmt(v ?? 0, 0)} kWh</strong></div>))}
        <span className="xs muted">Next 24 h from the 250 kWp roof. The EMS keeps more battery in reserve when the P10–P90 spread is wide.</span></div>}
    </Card>
  );
}

function Marginal() {
  const q = useGet('/connected/marginal-emissions');
  const d = q.data;
  return (
    <Card title="Marginal emissions now" provider="WattTime v3 (India: modelled proxy)" source={d?.source}>
      <Err e={q.error} />{d?.error && <div className="banner warn xs">{d.error}</div>}
      {d && !d.error && <div className="stack-sm small">
        <div className="row" style={{ gap: 8 }}><span className="num" style={{ fontFamily: 'var(--font-head)', fontSize: 30, fontWeight: 700 }}>{d.percentile}</span><span className="muted">/ 100 (higher = dirtier power on the margin)</span></div>
        <Bar v={d.percentile} max={100} color={d.percentile > 66 ? 'var(--danger)' : d.percentile > 33 ? 'var(--warning)' : 'var(--success)'} />
        <span>Cleanest hours ahead: <strong>{d.cleanestHours?.join(', ')}</strong> · dirtiest: <strong>{d.dirtiestHours?.join(', ')}</strong></span>
        <span className="xs muted">Marginal {d.marginalKgPerKwhRange?.[0]}–{d.marginalKgPerKwhRange?.[1]} kg CO₂/kWh. Used to time flexible loads; BRSR stays on the CEA factor.</span></div>}
    </Card>
  );
}

function Warnings() {
  const q = useGet('/connected/weather-warnings');
  const d = q.data;
  const tone = (c: string) => (c === 'Red' ? 'block' : c === 'Orange' || c === 'Yellow' ? 'warn' : 'ok') as 'ok' | 'warn' | 'block';
  return (
    <Card title="Weather warnings" provider={`IMD district warnings · ${d?.district ?? 'East Singhbhum'}`} source={d?.source}>
      <Err e={q.error} />{d?.error && <div className="banner warn xs">{d.error}</div>}
      {d?.days && <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>{d.days.map((x: J) => <Chip key={x.day} tone={tone(x.color)}>Day {x.day}: {x.warning}</Chip>)}</div>}
      {d?.active?.length > 0 && <span className="xs">Heat-wave days: the EMS pre-cools and shifts the paint oven early; supervisors get a hydration reminder.</span>}
    </Card>
  );
}

function GridMix() {
  const q = useGet('/connected/grid-mix');
  const d = q.data;
  const colors: Record<string, string> = { Coal: '#5b616b', Lignite: '#7a6f5d', Gas: '#c98b2f', Hydro: '#2f7fc9', Nuclear: '#8a5cc9', Solar: '#e3b505', Wind: '#4fb3a9', Biomass: '#6aa84f' };
  return (
    <Card title="State grid mix" provider="CEA installed capacity" source={d?.source}>
      <Err e={q.error} />{d?.error && <div className="banner warn xs">{d.error}</div>}
      {d?.mix && <><div style={{ display: 'flex', height: 14, borderRadius: 7, overflow: 'hidden' }}>{d.mix.map((m: J) => <div key={m.source} title={`${m.source} ${m.sharePct}%`} style={{ width: `${m.sharePct}%`, background: colors[m.source] ?? '#999' }} />)}</div>
        <div className="row xs" style={{ gap: 10, flexWrap: 'wrap' }}>{d.mix.map((m: J) => <span key={m.source}><span className="dot" style={{ background: colors[m.source] ?? '#999' }} /> {m.source} {m.sharePct}%</span>)}</div>
        <span className="xs muted">{d.state} · {fmt(d.totalMw, 0)} MW · as on {d.asOn}</span></>}
    </Card>
  );
}

function Exchanges() {
  const q = useGet('/connected/exchanges');
  const d = q.data;
  const max = d?.avgRsPerKwh ? Math.max(...(Object.values(d.avgRsPerKwh) as number[])) : 1;
  return (
    <Card title="Exchange comparison (day-ahead)" provider="IEX member API · PXIL / HPX member feeds" source={d?.source}>
      <Err e={q.error} />{d?.error && <div className="banner warn xs">{d.error}</div>}
      {d?.avgRsPerKwh && <div className="stack-sm small">{Object.entries(d.avgRsPerKwh as Record<string, number>).map(([k, v]) => (
        <div key={k} className="row" style={{ gap: 8, flexWrap: 'nowrap' }}><span style={{ width: 50 }}>{k}</span><Bar v={v} max={max} color={k === d.cheapest ? 'var(--success)' : 'var(--c4)'} /><strong style={{ width: 90, textAlign: 'right' }}>₹{fmt(v, 2)}/kWh</strong></div>))}
        <span className="xs muted">{d.note} Average volume: PXIL {d.avgVolumeMW?.PXIL} MW, HPX {d.avgVolumeMW?.HPX} MW.</span></div>}
    </Card>
  );
}

/* ---------------- plant data ---------------- */
function Machines() {
  const q = useQuery({ queryKey: ['connected', 'machines'], queryFn: () => api<J>('/connected/machines'), refetchInterval: 5000, retry: false });
  return (
    <Card title="Machine states" provider="OPC UA server (via REST gateway)" source={q.data?.source}>
      <Err e={q.error} />
      {q.data?.nodes && <table className="small" style={{ width: '100%' }}><tbody>{q.data.nodes.map((n: J) => (
        <tr key={n.node}><td className="muted">{n.name}</td><td style={{ textAlign: 'right' }}>{n.status !== 'Good' ? <Chip tone="warn">{n.status}</Chip> : typeof n.value === 'boolean' ? <Chip tone={n.value ? 'ok' : 'neutral'}>{n.value ? 'ON' : 'off'}</Chip> : <strong>{n.value}</strong>}</td></tr>))}</tbody></table>}
    </Card>
  );
}

function MeterCross() {
  const q = useQuery({ queryKey: ['connected', 'meter'], queryFn: () => api<J>('/connected/meter-crosscheck'), refetchInterval: 15000, retry: false });
  const d = q.data;
  return (
    <Card title="Second meter cross-check" provider="Schneider EcoStruxure PME (PowerLogic PM8000) vs DISCOM smart meter" source={d?.source}>
      <Err e={q.error} />
      {d && <div className="stack-sm small"><span>Incomer now <strong>{d.kw ?? '—'} kW</strong> · PF {d.pf ?? '—'} · {d.frequencyHz} Hz · {d.quality}</span>
        <span>EcoStruxure register <strong>{d.registerKwh ? fmt(d.registerKwh, 1) : '—'}</strong> vs utility <strong>{d.utilityRegisterKwh ? fmt(d.utilityRegisterKwh, 1) : '—'}</strong> kWh</span>
        {d.diffPct != null && <span><Chip tone={Math.abs(d.diffPct) <= 0.5 ? 'ok' : 'warn'}>{d.diffPct > 0 ? '+' : ''}{d.diffPct}%</Chip> {d.verdict}</span>}</div>}
    </Card>
  );
}

function Gateway() {
  const q = useQuery({ queryKey: ['connected', 'gw'], queryFn: () => api<J>('/connected/gateway'), refetchInterval: 10000, retry: false });
  const d = q.data;
  const r = d?.reported;
  return (
    <Card title="Site gateway" provider="AWS IoT Core device shadow" source={q.data?.source}>
      <Err e={q.error} />
      {d && r && <div className="stack-sm small"><span>{d.thing} · firmware {r.firmware} {d.inSync ? <Chip tone="ok">in sync</Chip> : <Chip tone="warn">update pending</Chip>}</span>
        <span>Devices online <strong>{r.devicesOnline}/{r.devicesTotal}</strong> · uplink {r.uplink} · queue {r.queueDepth} · CPU {r.cpuPct}%</span>
        <span className="xs muted">Shadow version {d.version}, last seen {d.ageS}s ago.</span></div>}
    </Card>
  );
}

/* ---------------- logistics, identity, finance ---------------- */
function Freight() {
  const [v, setV] = useState({ vehicle: 'JH05AX1234', weightT: 4.2, km: 86 });
  const m = useMutation({ mutationFn: () => api<J>('/connected/freight', { method: 'POST', body: v }) });
  return (
    <Card title="Dispatch trip carbon" provider="ULIP (VAHAN vehicle data) + Carbon Interface" source={m.data?.source}>
      <div className="row" style={{ gap: 6, flexWrap: 'wrap' }}>
        <input className="input" style={{ width: 120, minHeight: 34 }} value={v.vehicle} onChange={(e) => setV({ ...v, vehicle: e.target.value })} aria-label="Vehicle number" />
        <input className="input" style={{ width: 70, minHeight: 34 }} type="number" value={v.weightT} onChange={(e) => setV({ ...v, weightT: Number(e.target.value) })} aria-label="Tonnes" />t
        <input className="input" style={{ width: 70, minHeight: 34 }} type="number" value={v.km} onChange={(e) => setV({ ...v, km: Number(e.target.value) })} aria-label="Kilometres" />km
        <button className="btn sm" onClick={() => m.mutate()} disabled={m.isPending}>{m.isPending ? '…' : 'Estimate'}</button></div>
      {m.data && <span className="small">{m.data.vehicle.class}, {m.data.vehicle.fuel}, {m.data.vehicle.norms}, GVW {fmt(m.data.vehicle.gvwKg, 0)} kg → <strong>{fmt(m.data.kgCo2e, 1)} kg CO₂e</strong> ({m.data.kgPerTkm} kg/t-km)</span>}
      <Err e={m.error} />
    </Card>
  );
}

function Company() {
  const [cin, setCin] = useState('U28999JH2009PTC012345');
  const m = useMutation({ mutationFn: () => api<J>(`/connected/company?cin=${encodeURIComponent(cin)}`) });
  return (
    <Card title="Company check" provider="MCA master data (via a KYB provider)" source={m.data?.source}>
      <div className="row" style={{ gap: 6 }}><input className="input" style={{ flex: 1, minWidth: 200 }} value={cin} onChange={(e) => setCin(e.target.value)} aria-label="CIN" />
        <button className="btn sm" onClick={() => m.mutate()} disabled={m.isPending}>{m.isPending ? '…' : 'Check'}</button></div>
      {m.data && <span className="small"><strong>{m.data.company_name}</strong> · <Chip tone={m.data.company_status === 'Active' ? 'ok' : 'block'}>{m.data.company_status}</Chip><br />
        <span className="xs muted">Incorporated {m.data.date_of_incorporation} · {m.data.roc} · paid-up ₹{fmt(m.data.paid_up_capital, 0)} · {m.data.directors?.length} directors</span></span>}
      <Err e={m.error} />
    </Card>
  );
}

function GreenLoan() {
  const [amt, setAmt] = useState(2_500_000);
  const m = useMutation({ mutationFn: () => api<J>('/connected/green-loan', { method: 'POST', body: { amount: amt } }) });
  const d = m.data;
  return (
    <Card title="Green loan on verified savings" provider="Account Aggregator (consent) → OCEN lenders" source={d?.source} span>
      <p className="small muted">The owner approves a one-time consent in their AA app. Twelve months of bank summary plus the EMS's verified saving go to lenders, who return offers.</p>
      <div className="row" style={{ gap: 8 }}><span className="small">Amount ₹</span><input className="input" type="number" style={{ width: 140 }} value={amt} onChange={(e) => setAmt(Number(e.target.value))} aria-label="Loan amount" />
        <button className="btn sm" onClick={() => m.mutate()} disabled={m.isPending}>{m.isPending ? 'Waiting for consent…' : 'Request consent & offers'}</button></div>
      {d?.consent === 'PENDING' && <div className="banner info xs">{d.note}</div>}
      {d?.offers && <><span className="small">Consent <Chip tone="ok">{d.consent}</Chip> · {d.bank.months} months · average inflow ₹{fmt(d.bank.avgMonthlyInflow, 0)}/month · average balance ₹{fmt(d.bank.avgBalance, 0)} · bounces {d.bank.bounces12m} · verified EMS saving {d.verifiedSavingPct ?? '—'}% → green score {d.greenScore}</span>
        <table className="small" style={{ width: '100%' }}><thead><tr><th style={{ textAlign: 'left' }}>Lender</th><th>Rate</th><th>Tenure</th><th>EMI</th><th>Fee</th></tr></thead><tbody>
          {d.offers.map((o: J) => <tr key={o.offerId}><td>{o.lender}</td><td style={{ textAlign: 'center' }}><strong>{o.interestRate}%</strong></td><td style={{ textAlign: 'center' }}>{o.tenureMonths} mo</td><td style={{ textAlign: 'center' }}>₹{fmt(o.emi, 0)}</td><td style={{ textAlign: 'center' }}>{o.processingFeePct}%</td></tr>)}
        </tbody></table></>}
      <Err e={m.error} />
    </Card>
  );
}

function CreditPrices() {
  const q = useGet('/connected/credit-prices');
  const d = q.data;
  return (
    <Card title="Credit market prices" provider="Carbonmark (Indian projects)" source={d?.source}>
      <Err e={q.error} />{d?.error && <div className="banner warn xs">{d.error}</div>}
      {d?.medianUsdPerT && <div className="stack-sm small">{Object.entries(d.medianUsdPerT as Record<string, number>).map(([k, v]) => (
        <div key={k} className="row-between"><span>{k}</span><strong>${fmt(v, 2)}/t{d.inrPerUsd ? ` · ₹${fmt(v * d.inrPerUsd, 0)}` : ''}</strong></div>))}
        <span className="xs muted">Median of {d.listings} listings. {d.fxNote}. Used as a reference when the cluster sells credits.</span></div>}
    </Card>
  );
}

/* ---------------- FMCG ---------------- */
function LabResults() {
  const [lot, setLot] = useState('WF-2604');
  const m = useMutation({ mutationFn: () => api<J>(`/connected/lab-results?lot=${encodeURIComponent(lot)}`) });
  return (
    <Card title="Lab results for a material lot" provider="QC lab LIMS" source={m.data?.source}>
      <div className="row" style={{ gap: 6 }}><input className="input" style={{ width: 120, minHeight: 34 }} value={lot} onChange={(e) => setLot(e.target.value)} aria-label="Lot" />
        <button className="btn sm" onClick={() => m.mutate()} disabled={m.isPending}>{m.isPending ? '…' : 'Fetch'}</button></div>
      {m.data?.tests && <table className="small" style={{ width: '100%' }}><tbody>{m.data.tests.map((t: J) => (
        <tr key={t.name}><td>{t.name}</td><td style={{ textAlign: 'right' }}>{t.result} {t.unit}</td><td className="xs muted">{t.limitType} {t.limit}</td><td><Chip tone={t.status === 'PASS' ? 'ok' : 'block'}>{t.status}</Chip></td></tr>))}</tbody></table>}
      <Err e={m.error} />
    </Card>
  );
}

function Products() {
  const q = useGet('/connected/products');
  return (
    <Card title="Product master & pack QR" provider="GS1 India DataKart · GS1 Digital Link" source={q.data?.[0]?.source}>
      <Err e={q.error} />
      {(q.data as J[] | undefined)?.map((p) => (
        <div key={p.sku} className="row-between small" style={{ borderTop: '1px solid var(--border)', paddingTop: 4 }}>
          <span><strong>{p.productDescription ?? p.sku}</strong> · {p.brandName}<br /><span className="xs muted">GTIN {p.gtin}</span></span>
          {p.digitalLink && <a className="xs" href={p.digitalLink} target="_blank" rel="noreferrer">Digital Link</a>}{p.error && <Chip tone="warn">unavailable</Chip>}
        </div>))}
    </Card>
  );
}

const Section = ({ title, sub, children }: { title: string; sub: string; children: ReactNode }) => (
  <section className="stack-sm"><div><h2 style={{ margin: 0 }}>{title}</h2><span className="small muted">{sub}</span></div><div className="grid g3">{children}</div></section>
);

export default function Connected({ fmcg = false }: { fmcg?: boolean }) {
  if (fmcg) {
    return (
      <div className="stack">
        <PageHead title="Connected services" sub="Lab and product-master data flowing into the batch record." />
        <Section title="Quality & product" sub="LIMS results per lot; GS1 product records for the pack QR"><LabResults /><Products /></Section>
      </div>
    );
  }
  return (
    <div className="stack">
      <PageHead title="Connected services" sub="Features built on external APIs: government systems, the grid, lenders, labs and plant protocols. Every card shows whether its answer came from the live service or the local dummy API." />
      <Section title="Capture without typing" sub="E-way bills, voice notes, certificates and meter photos become ledger evidence"><EwayBills /><VoiceNote /><Certificate /><MeterPhoto /></Section>
      <Section title="Grid & weather signals" sub="More inputs for the EMS: a probabilistic forecast, the marginal-emissions signal, warnings, the state mix and other exchanges"><SolarCompare /><Marginal /><Exchanges /><Warnings /><GridMix /></Section>
      <Section title="Plant systems" sub="Second meters, PLC states and the gateway fleet"><MeterCross /><Machines /><Gateway /></Section>
      <Section title="Money, logistics & identity" sub="Green loans on verified savings, credit prices, trip carbon and company checks"><GreenLoan /><CreditPrices /><Freight /><Company /></Section>
    </div>
  );
}
