// Builds CarbonKhata_Product_Documentation.docx
const fs = require('fs');
const D = require('docx');
const { Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, ShadingType, AlignmentType, BorderStyle,
  HeadingLevel, LevelFormat, Header, Footer, PageNumber, PageBreak, VerticalAlign, TableLayoutType } = D;

const S = process.argv[2], OUT = process.argv[3];
const SIZES = JSON.parse(fs.readFileSync(`${S}/sizes.json`));
const CAT = JSON.parse(fs.readFileSync(`${S}/catalog.json`));
const PROF = JSON.parse(fs.readFileSync(`${S}/profiles.json`));
const TW = JSON.parse(fs.readFileSync(`${S}/twin.json`)).last24;
const EXP = JSON.parse(fs.readFileSync(`${S}/experiment.json`));

const C = { g: '0B5D3B', g2: '3F8F63', mint: '9FD5AE', mint2: 'E9F4EC', amber: 'F2A900', amb2: 'FDF5E0', blue: '1D5FA8', blue2: 'E8EFF8', brown: '8A5A00',
  ink: '1E2622', mut: '56635B', line: 'D5DDD8', red: 'B42318', red2: 'FCEBEA', bg: 'F4F6F4', white: 'FFFFFF' };
const FONT = 'Arial';
const W = 9746;            // content width in DXA (A4 minus 0.75" margins)
const WPX = 649;           // content width in px at 96 dpi
let figN = 0, tabN = 0;

// ---------------------------------------------------------------- text helpers
function runs(text, base = {}) {
  // **bold**, _italic_ (simple, non-nested)
  const out = [];
  const re = /(\*\*[^*]+\*\*|_[^_]+_)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith('**')) out.push(new TextRun({ ...base, text: t.slice(2, -2), bold: true }));
    else out.push(new TextRun({ ...base, text: t.slice(1, -1), italics: true }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const P = (text, o = {}) => new Paragraph({ children: runs(text, o.run || {}), spacing: { after: o.after ?? 140, before: o.before ?? 0, line: 300 }, alignment: o.align, keepNext: o.keepNext });
const Lead = (text) => new Paragraph({ children: runs(text, { size: 26, color: C.mut }), spacing: { after: 220, line: 330 } });
const B = (text, lvl = 0) => new Paragraph({ numbering: { reference: 'bul', level: lvl }, children: runs(text), spacing: { after: 70, line: 290 } });
const Bs = (arr) => arr.map((t) => B(t));
const Num = (ref) => (text) => new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(text), spacing: { after: 80, line: 290 } });
const Spacer = (pt = 6) => new Paragraph({ children: [], spacing: { after: pt * 20 } });

function Eyebrow(t) { return new Paragraph({ children: [new TextRun({ text: t.toUpperCase(), bold: true, color: C.g2, size: 18, characterSpacing: 40 })], spacing: { after: 60 }, keepNext: true }); }
function H1(num, title, eyebrow) {
  return [
    new Paragraph({ children: [new PageBreak()] }),
    new Paragraph({ children: [new TextRun({ text: (typeof num === 'number' ? String(num).padStart(2, '0') : num), bold: true, color: C.mint, size: 72 })], spacing: { after: 0 }, keepNext: true }),
    Eyebrow(eyebrow),
    new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(title)] }),
    new Paragraph({ border: { bottom: { style: BorderStyle.SINGLE, size: 12, color: C.g, space: 1 } }, spacing: { after: 240 }, children: [] }),
  ];
}
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const H3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });

// ---------------------------------------------------------------- images
function img(path, wpx) {
  const [w, h] = SIZES[path];
  const width = Math.round(wpx), height = Math.round(wpx * h / w);
  return new ImageRun({ type: path.endsWith('.png') ? 'png' : 'jpg', data: fs.readFileSync(path), transformation: { width, height } });
}
function Fig(path, caption, wpx = WPX, opts = {}) {
  figN++;
  return [
    new Paragraph({ children: [img(path, wpx)], alignment: AlignmentType.CENTER, spacing: { before: 120, after: 80 }, keepNext: true }),
    new Paragraph({ children: [new TextRun({ text: `Figure ${figN}. `, bold: true, color: C.g, size: 17 }), ...runs(caption, { color: C.mut, size: 17 })], alignment: AlignmentType.LEFT, spacing: { after: 260 } }),
  ];
}
const fig = (n) => `${S}/fig/${n}.png`;
const shot = (n) => `${S}/img/${n}.jpg`;

// framed screenshot: thin border via a one-cell table
function Shot(name, caption, wpx = WPX - 14) {
  figN++;
  const t = new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ children: [new TableCell({
      width: { size: W, type: WidthType.DXA }, borders: allBorders(C.line, 6), margins: { top: 60, bottom: 60, left: 60, right: 60 },
      children: [new Paragraph({ children: [img(shot(name), wpx)], alignment: AlignmentType.CENTER })] })] })] });
  return [t, new Paragraph({ children: [new TextRun({ text: `Figure ${figN}. `, bold: true, color: C.g, size: 17 }), ...runs(caption, { color: C.mut, size: 17 })], spacing: { before: 80, after: 260 } })];
}
// two or three images side by side
function Gallery(items, caption) {
  figN++;
  const n = items.length, cw = Math.floor(W / n), pw = Math.floor(WPX / n) - 14;
  const t = new Table({ width: { size: cw * n, type: WidthType.DXA }, columnWidths: Array(n).fill(cw), rows: [new TableRow({ children: items.map(([p, label, wOverride]) => new TableCell({
    width: { size: cw, type: WidthType.DXA }, borders: noBorders(), margins: { left: 60, right: 60 }, verticalAlign: VerticalAlign.TOP,
    children: [new Paragraph({ children: [img(p, wOverride || pw)], alignment: AlignmentType.CENTER, spacing: { after: 60 } }),
      new Paragraph({ children: [new TextRun({ text: label, size: 16, color: C.mut, bold: true })], alignment: AlignmentType.CENTER })] })) })] });
  return [t, new Paragraph({ children: [new TextRun({ text: `Figure ${figN}. `, bold: true, color: C.g, size: 17 }), ...runs(caption, { color: C.mut, size: 17 })], spacing: { before: 80, after: 260 } })];
}

// ---------------------------------------------------------------- tables
function allBorders(color, size = 4) { const b = { style: BorderStyle.SINGLE, size, color }; return { top: b, bottom: b, left: b, right: b }; }
function noBorders() { const b = { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' }; return { top: b, bottom: b, left: b, right: b }; }
function Tbl(headers, rows, widths, o = {}) {
  tabN++;
  const sum = widths.reduce((a, b) => a + b, 0);
  const ws = widths.map((x) => Math.floor(x * W / sum));
  ws[ws.length - 1] += W - ws.reduce((a, b) => a + b, 0);
  const fs_ = o.size || 17;
  const hb = { style: BorderStyle.SINGLE, size: 4, color: C.line };
  const cellB = { top: hb, bottom: hb, left: { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' }, right: { style: BorderStyle.NONE, size: 0, color: 'FFFFFF' } };
  const head = new TableRow({ tableHeader: true, children: headers.map((h, i) => new TableCell({ width: { size: ws[i], type: WidthType.DXA }, shading: { fill: C.g, type: ShadingType.CLEAR, color: 'auto' },
    borders: cellB, margins: { top: 70, bottom: 70, left: 100, right: 100 }, children: [new Paragraph({ children: [new TextRun({ text: h, bold: true, color: C.white, size: fs_ })] })] })) });
  const body = rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) => {
    const cell = typeof c === 'object' && c !== null ? c : { t: String(c) };
    return new TableCell({ width: { size: ws[i], type: WidthType.DXA }, borders: cellB, margins: { top: 60, bottom: 60, left: 100, right: 100 },
      shading: { fill: cell.fill || (ri % 2 ? C.bg : C.white), type: ShadingType.CLEAR, color: 'auto' }, verticalAlign: VerticalAlign.CENTER,
      children: [new Paragraph({ alignment: cell.align, children: runs(cell.t, { size: fs_, color: cell.color || C.ink, bold: cell.bold || (o.boldFirst && i === 0) }) })] });
  }) }));
  const out = [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: ws, rows: [head, ...body] })];
  if (o.caption) out.push(new Paragraph({ children: [new TextRun({ text: `Table ${tabN}. `, bold: true, color: C.g, size: 17 }), ...runs(o.caption, { color: C.mut, size: 17 })], spacing: { before: 80, after: 260 } }));
  else out.push(Spacer(8));
  return out;
}

// callout box
function Callout(title, body, tone = 'g') {
  const fill = { g: C.mint2, a: C.amb2, b: C.blue2, r: C.red2 }[tone], bar = { g: C.g, a: C.amber, b: C.blue, r: C.red }[tone];
  const kids = [];
  if (title) kids.push(new Paragraph({ children: [new TextRun({ text: title, bold: true, color: bar === C.amber ? C.brown : bar, size: 20 })], spacing: { after: 60 } }));
  (Array.isArray(body) ? body : [body]).forEach((t) => kids.push(new Paragraph({ children: runs(t, { size: 19 }), spacing: { after: 60, line: 280 } })));
  return [new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [W], rows: [new TableRow({ cantSplit: true, children: [new TableCell({ width: { size: W, type: WidthType.DXA },
    shading: { fill, type: ShadingType.CLEAR, color: 'auto' }, margins: { top: 140, bottom: 120, left: 220, right: 220 },
    borders: { top: { style: BorderStyle.NONE, size: 0, color: fill }, bottom: { style: BorderStyle.NONE, size: 0, color: fill }, right: { style: BorderStyle.NONE, size: 0, color: fill }, left: { style: BorderStyle.SINGLE, size: 36, color: bar } },
    children: kids })] })] }), Spacer(8)];
}

// KPI tiles
function Kpis(items, cols = 4) {
  const cw = Math.floor(W / cols);
  const rows = [];
  for (let i = 0; i < items.length; i += cols) {
    const slice = items.slice(i, i + cols);
    while (slice.length < cols) slice.push(null);
    rows.push(new TableRow({ cantSplit: true, children: slice.map((k) => new TableCell({ width: { size: cw, type: WidthType.DXA },
      borders: allBorders(C.white, 24), shading: { fill: k ? (k[3] || C.mint2) : C.white, type: ShadingType.CLEAR, color: 'auto' }, margins: { top: 160, bottom: 140, left: 180, right: 140 },
      children: k ? [new Paragraph({ children: [new TextRun({ text: k[0], bold: true, size: 44, color: k[4] || C.g })], spacing: { after: 40 } }),
        new Paragraph({ children: [new TextRun({ text: k[1], bold: true, size: 17, color: C.ink })], spacing: { after: 30 } }),
        ...(k[2] ? [new Paragraph({ children: [new TextRun({ text: k[2], size: 15, color: C.mut })] })] : [])] : [new Paragraph('')] })) }));
  }
  return [new Table({ width: { size: cw * cols, type: WidthType.DXA }, columnWidths: Array(cols).fill(cw), rows }), Spacer(8)];
}

// ================================================================= numbers from the ledger / twin / experiment
const pct = (a, b) => ((1 - a / b) * 100).toFixed(1);
const inr = (v) => '₹' + Math.round(v).toLocaleString('en-IN');
const N = {
  cost: pct(TW.cost, TW.naiveCost), kg: pct(TW.kg, TW.naiveKg), eve: pct(TW.eve, TW.naiveEve), peak: pct(TW.peak, TW.naivePeak),
  costA: inr(TW.cost), costB: inr(TW.naiveCost), kgA: Math.round(TW.kg).toLocaleString('en-IN'), kgB: Math.round(TW.naiveKg).toLocaleString('en-IN'),
  eveA: Math.round(TW.eve), eveB: Math.round(TW.naiveEve), peakA: Math.round(TW.peak), peakB: Math.round(TW.naivePeak),
  saveDay: TW.naiveCost - TW.cost, kgDay: TW.naiveKg - TW.kg,
};
const ok = EXP.filter((r) => r.out === 'ok').map((r) => r.ms).sort((a, b) => a - b);
const circ = EXP.filter((r) => r.out === 'circuit');
const failed = EXP.filter((r) => r.out !== 'ok' && r.out !== 'circuit');
const E = { n: EXP.length, ok: ok.length, p50: Math.round(ok[Math.floor(ok.length / 2)]), p95: Math.round(ok[Math.floor(ok.length * 0.95)]), circ: circ.length, cmax: Math.max(...circ.map((r) => r.ms)).toFixed(1),
  fail: failed.length, c0: Math.round(Math.min(...circ.map((r) => r.t))), c1: Math.round(Math.max(...circ.map((r) => r.t))) };
const tierCount = (p) => CAT.filter((c) => c.priority === p).length;

// ================================================================= content
const body = [];
const add = (...xs) => xs.forEach((x) => (Array.isArray(x) ? body.push(...x) : body.push(x)));

// ---------- document control + contents
add(Eyebrow('About this document'));
add(new Paragraph({ heading: HeadingLevel.TITLE, children: [new TextRun('CarbonKhata Product Documentation')] }));
add(Lead('A complete guide to what CarbonKhata does, how it is built, what it changes for a manufacturer, and how it connects to the outside world.'));
add(Tbl(['Item', 'Detail'], [
  ['Product', 'CarbonKhata: supplier-side ESG, energy and carbon-ledger platform for Indian MSME manufacturers'],
  ['Version', 'Documentation v1.0 for the demo build of December 2026'],
  ['Audience', 'Prospective customers (plant owners, ESG leads), their OEM and brand buyers, lenders, and technical evaluators'],
  ['Data', 'Every company, person, plant and figure is **fictional demo data**. Numbers come from the product\'s own ledger, its live energy twin, or a calculation shown next to them'],
  ['Honesty labels', '**Measured** = taken from the running system. **Assumed** = an engineering assumption, stated as such. **Verify** = a public price or term we could not confirm'],
], [1.2, 4.2], { boldFirst: true }));
add(Spacer(6));
add(H2('Contents'));
const toc = [
  ['01', 'Executive summary', 'The product, the outcome and the numbers on one page'],
  ['02', 'The customer and the problem', 'Who we serve, what hurts today, and why now'],
  ['03', 'How CarbonKhata works', 'Every module, screen by screen'],
  ['04', 'System architecture', 'Layers, data flows, tenancy, security and deployment'],
  ['05', 'Design: from sketch to product', 'Design thinking, low- and high-fidelity prototypes, design system'],
  ['06', 'Impact', 'Measured cost, carbon and peak-demand results'],
  ['07', 'External APIs and the cost-benefit analysis', '37 APIs assessed, 31 integrated, 6 with no API'],
  ['08', 'Built for the real world', 'How the dummy APIs imitate latency, jitter, limits and outages, and how the product survives them'],
  ['09', 'Quality, roadmap and open items', 'Tests, go-live path, and what still needs verifying'],
  ['A', 'Appendix: API reference', 'Product endpoints and the behaviour profile of every dummy API'],
];
add(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: [900, 3600, 5246], rows: toc.map(([n, t, d]) => new TableRow({ children: [
  new TableCell({ width: { size: 900, type: WidthType.DXA }, borders: { ...noBorders(), bottom: { style: BorderStyle.SINGLE, size: 4, color: C.line } }, margins: { top: 110, bottom: 110 }, children: [new Paragraph({ children: [new TextRun({ text: n, bold: true, color: C.g2, size: 26 })] })] }),
  new TableCell({ width: { size: 3600, type: WidthType.DXA }, borders: { ...noBorders(), bottom: { style: BorderStyle.SINGLE, size: 4, color: C.line } }, margins: { top: 110, bottom: 110 }, children: [new Paragraph({ children: [new TextRun({ text: t, bold: true, size: 21 })] })] }),
  new TableCell({ width: { size: 5246, type: WidthType.DXA }, borders: { ...noBorders(), bottom: { style: BorderStyle.SINGLE, size: 4, color: C.line } }, margins: { top: 110, bottom: 110 }, children: [new Paragraph({ children: [new TextRun({ text: d, size: 18, color: C.mut })] })] }),
] })) }));

// ---------- 01 executive summary
add(H1(1, 'Executive summary', 'The one-page version'));
add(Lead('Indian MSME manufacturers are being asked by their buyers, lenders and regulators to prove their carbon numbers. Most of them keep stock on paper and pay power bills they cannot control. CarbonKhata turns the registers they already keep into a checked, audit-ready carbon ledger, and runs their energy so the same plant costs less and emits less.'));
add(Kpis([
  [`−${N.cost}%`, 'Energy cost', `${N.costA} vs ${N.costB} in 24 h`],
  [`−${N.kg}%`, 'CO₂ from power', `${N.kgA} vs ${N.kgB} kg in 24 h`],
  [`−${N.eve}%`, 'Evening-peak import', `${N.eveA} vs ${N.eveB} kWh`],
  [`${N.peakA} kW`, 'Peak demand held', `vs ${N.peakB} kW without the EMS`],
  ['31', 'Integrations built', '37 assessed · 6 have no API', C.blue2, C.blue],
  ['12', 'Automatic checks', 'V01–V12 on every entry', C.blue2, C.blue],
  ['95', 'Automated tests', 'API, hub, web and simulator', C.blue2, C.blue],
  ['< 1 ms', 'Fail-fast in an outage', 'circuit breaker, measured', C.blue2, C.blue],
]));
add(P('_Energy results are measured on the demo plant over its last 24 hours, against a twin of the same plant that runs without the optimiser. They are simulated results, not a customer\'s audited savings._', { run: { size: 17, color: C.mut } }));
add(H2('What CarbonKhata does'));
add(Tbl(['Verb', 'What happens', 'Who it helps'], [
  ['**Measure**', 'Paper registers, smart meters, bills, WhatsApp messages, voice notes and e-way bills become one ledger', 'Store keeper, ESG custodian'],
  ['**Check**', '12 rules (V01–V12) catch typos, duplicate slips, negative stock and bill errors before anything reaches a report', 'ESG custodian, auditor'],
  ['**Optimise**', 'Every 15 minutes the EMS chooses between solar, battery, gas genset, green power, exchange and DISCOM power', 'Managing director, plant head'],
  ['**Report**', 'Carbon passport per part for each OEM, CBAM-style file, BRSR Principle 6, product carbon footprint, lender pack', 'OEM buyer, exporter, lender'],
  ['**Monetise**', 'Solar carbon-credit vintages with a double-counting guard, and green-loan offers priced on verified savings', 'Managing director, CFO'],
], [1, 3.4, 1.6], { caption: 'The five things CarbonKhata does.' }));
add(H2('Why it is different'));
add(Bs([
  '**It starts from the register, not a survey.** The store keeper keeps working the way they do today; the ledger fills itself from phones, WhatsApp, meters and government systems.',
  '**Every number is traceable.** Each figure in a passport or report links back to ledger entries, their evidence photos and an append-only, hash-chained audit trail.',
  '**It pays for itself.** The same platform that produces the carbon number runs the plant\'s energy, so the saving funds the reporting.',
  '**It is built for Indian infrastructure.** E-way bills, GSTIN, Udyam, Account Aggregator, OCEN, Bhashini, IEX, OpenADR and the DISCOM smart meter are first-class connections.',
  '**It is built to survive bad days.** Every external API runs behind timeouts, retries, a circuit breaker and a last-good cache, and we tested it against dummies that deliberately misbehave.',
]));

// ---------- 02 customer and problem
add(H1(2, 'The customer and the problem', 'Who we serve'));
add(Lead('Our first customer is a 100–500 person engineering MSME that supplies large OEMs: a fabrication shop, a forging unit, a body builder. Our demo plant is Vardhan Body Works, a fictional tipper-body maker in a Jamshedpur cluster that supplies three OEMs.'));
add(H2('The people in the plant and around it'));
add(Tbl(['Persona', 'Role', 'Today', 'With CarbonKhata'], [
  ['**Ramesh**', 'Store keeper (operator)', 'Writes issues and receipts in a paper register; slips pile up in a drawer', 'Taps a quantity on the phone or sends a WhatsApp text, photo or Hindi voice note'],
  ['**Priya**', 'Accounts & ESG custodian', 'Re-keys registers and bills into spreadsheets every quarter for each OEM', 'Reviews held entries, closes the month, sends passports in one click'],
  ['**Managing director**', 'Owner', 'Pays a power bill set by peak demand and evening tariff; no view of carbon', 'Approves month close; sees the saving the EMS made; applies for a green loan'],
  ['**OEM ESG team**', 'Buyer', 'Chases hundreds of suppliers for numbers it cannot verify', 'Sees consented suppliers\' passports per part, with evidence behind them'],
  ['**Meena**', 'QC & ESG manager, Annapurna Foods', 'Tracks batches, lab tests and ingredient lots in separate systems', 'Releases batches through a QC gate; recalls every affected pack in one click'],
  ['**Cluster coordinator**', 'Industrial association', 'No shared data on power or waste across member plants', 'Runs a power pool and a resource exchange with a common scoreboard'],
], [1.1, 1.3, 2.2, 2.4], { caption: 'Personas used throughout the design. Names and companies are fictional.' }));
add(H2('What hurts today'));
add(Bs([
  '**Buyers are asking.** OEMs need supplier (Scope 3) numbers for their own BRSR Core and value-chain disclosures, and exporters to the EU need embedded emissions per product for CBAM.',
  '**The data exists, but on paper.** Stock registers, slips, bills and e-way bills hold everything needed, but in formats no one can audit.',
  '**Manual numbers are not trusted.** One extra zero in a steel register can make a part look ten times dirtier; nobody catches it until a buyer does.',
  '**Power is the biggest controllable cost.** Evening peak tariffs and contract-demand penalties cost more than most plants realise, and they have no tool to act on exchange prices or solar forecasts.',
  '**Compliance software is built for large companies.** It assumes an ERP, an ESG team and a consultant. An MSME has none of these.',
]));
add(Callout('Our design brief, in one sentence', 'An MSME must be able to prove its carbon number to a buyer, cheaply and credibly, without changing how the shop floor works, and it should make money doing it.'));

// ---------- 03 how it works
add(H1(3, 'How CarbonKhata works', 'Module by module'));
add(Lead('The product is organised the way a plant thinks: Measure, Optimise, Report, Monetise, Scale and Connect. Each module below shows the real screen, running on the demo plant.'));

add(H2('3.1 Live plant'));
add(P('The home screen is a live picture of the plant. Load from the incomer smart meter arrives every minute; each field device (meters, CO₂ analysers, the solar inverter, the battery) has its own tile and sparkline. The top row answers the owner\'s questions: how much power now, how many bodies on the line, kWh and CO₂ today, and, most important, how many entries are **held for review**. Updates stream in over Server-Sent Events; no one presses refresh.'));
add(Shot('live', 'Live plant: load, production, energy, CO₂ and held entries, with every field device streaming.'));

add(H2('3.2 Capture and checks'));
add(P('Entries come from wherever the work happens. The phone screen is built for one hand and gloves: pick a register, type a quantity, add the slip number and a photo, save. If the network drops, entries queue on the phone and post exactly once when it returns, because each carries an idempotency key.'));
add(Gallery([[shot('phone_capture'), 'Phone capture', 190], [shot('phone_whatsapp'), 'WhatsApp: text, photo, Hindi voice', 190], [shot('pub_part'), 'Public passport page (QR)', 190]],
  'Capture on the phone and on WhatsApp. A Hindi voice note ("एलपीजी उन्नीस किलो") is transcribed by Bhashini and posted as LPG 19 kg. A reused slip is refused as V10.'));
add(P('Every entry, from any source, passes the same checks. Three run live and can hold an entry immediately: **V12** (stock would go negative), **V01** (an order of magnitude above normal) and **V10** (the slip or document was already used). The rest run across months of history: missing months, registers that do not balance, contract demand exceeded, bill arithmetic, kWh vs kVAh, and intensity outliers.'));
add(Fig(fig('ledger'), 'The life of one entry. A held entry never reaches emissions, passports or reports until a person fixes, confirms or rejects it.'));
add(Shot('capture_desktop', 'Capture & checks on the desktop: smart-meter pull, photo evidence, bill upload and manual register entry.'));

add(H2('3.3 Energy & grid: the EMS'));
add(P('Every 15 minutes (96 blocks a day) the energy management system decides how to run the plant for the next block. It reads exchange prices, the DISCOM time-of-day tariff, the solar forecast, grid carbon intensity, the battery\'s charge and the production plan, then sets the battery, the gas genset and flexible loads, and chooses where to buy power. A **naive twin** runs the same plant with no optimiser, in parallel, so every rupee of saving is measured, not claimed.'));
add(Fig(fig('ems'), 'Signals in, decisions out: the EMS loop that runs every 15 minutes.'));
add(Shot('energy', 'Energy & grid: grid purchase through the cluster pool, solar forecast for the next 48 h, live grid carbon, and long-term solar resource.'));
add(Shot('energy_lower', 'How every 15-minute block was supplied over the last 24 h, with live status of solar, battery, genset and flexible loads.'));

add(H2('3.4 Part passports and the OEM portal'));
add(P('Each finished part gets a carbon passport: purchased steel (the precursor), plant direct emissions, electricity, and the renewable share of the power it used, computed from the minutes it spent on the line. Passports are routed to the OEM that ordered the part, and each OEM sees only its own. The public QR page works on any phone with no login. One passport in the demo, tipper body VBW-00030, carries **7,618 kg CO₂e**: 7,457 kg from purchased steel and 161 kg from the plant, with 55% renewable power.'));
add(Shot('parts', 'Part passports for OEM A: per-body direct, electricity and steel emissions, with the renewable share and a QR per body.'));
add(Shot('oem', 'The OEM portal: only suppliers that gave consent, their stage, data-quality score and intensity trend.'));

add(H2('3.5 Credits & BRSR'));
add(P('Rooftop-solar generation becomes carbon-credit vintages (kWh × grid factor × 0.9). A slider splits the reduction between credits and OEM claims, and a **double-counting guard** keeps the two shares summing to 100%, so the same tonne is never sold twice. The same screen produces the BRSR Principle 6 indicators.'));
add(Shot('credits', 'Credits & BRSR: eligible and allocated tonnes, project pipeline, and who owns each tonne.'));

add(H2('3.6 FMCG batch tracing'));
add(P('For food co-packers the same ledger traces batches. Each batch passes a QC release gate (moisture, fill weight, seal integrity, label, microbiology). If an ingredient lot is flagged, every batch that used it is recalled with its packs and distributors listed, and the consumer QR page changes to _Do not consume_. Each brand sees only its own products.'));
add(Shot('batches', 'Batch tracing for Annapurna Foods: batches, tests, release status and carbon per pack.'));

add(H2('3.7 Cluster symbiosis'));
add(P('Plants in an industrial cluster can pool their power through one licensed trader, net their deviations and trade by-products (scrap, heat, water) through a resource exchange with paired sender and receiver lines. The coordinator sees cluster totals and the pool, never a member\'s ledger.'));
add(Shot('cluster', 'The Adityapur Green Cluster: pooled demand, savings, CO₂ avoided, and live material and energy exchanges.'));

add(H2('3.8 Connected services'));
add(P('A single screen brings together the features built on external systems: steel receipts from e-way bills, Hindi voice notes, mill test certificates read by Document AI, meter photos read by Claude vision, solar and marginal-emission forecasts, exchange prices, machine states, gateway health, green loans, credit prices, trip carbon and company checks. Every card shows where its answer came from and whether it came from the dummy or the live service.'));
add(Shot('connected', 'Connected services: capture without typing, and grid and weather signals.'));
add(Shot('connected_lower', 'Connected services: plant systems, money, logistics and identity.'));
add(Shot('sources', 'Data sources & APIs: each provider\'s mode, p50, p95, jitter and success rate, measured from real calls, with a Test-now button.'));

// ---------- 04 architecture
add(H1(4, 'System architecture', 'How it is built'));
add(Lead('CarbonKhata is a FastAPI service over PostgreSQL, with an MQTT ingest path for meters, a React web app, and one resilient client for every external API. The plant simulator used in demos is a separate process that talks to the product only the way a real plant would.'));
add(Fig(fig('arch'), 'Five layers from the plant floor to the people who use the numbers.'));
add(H2('4.1 Components'));
add(Tbl(['Component', 'Technology', 'Responsibility'], [
  ['Product API', 'Python 3.12, FastAPI', 'Auth, workspace, ledger, validation, capture, sharing, onboarding, live, energy, reports, credits, FMCG, cluster, connected services'],
  ['Domain logic', 'Pure Python', 'Ledger, validation V01–V12, emissions, measures, exports (OEM file, BRSR P6, PCF, CBAM-style, lender pack), grid/EMS brain, FMCG, cluster'],
  ['Live twin', 'Python + MQTT', 'Builds the plant\'s live state from meter frames, runs the EMS block loop and the naive twin, persists decisions and passports'],
  ['Integrations', 'httpx + resilient client', '30 providers through one client: timeouts, retries, circuit breaker, cache, fallback, telemetry'],
  ['Database', 'PostgreSQL 16 + TimescaleDB', 'All tenant data; 15-minute meter readings as a hypertable; append-only audit trigger'],
  ['Web app', 'React, Vite, TanStack Query', 'All product screens; live updates over Server-Sent Events'],
  ['Scheduler', 'APScheduler', 'Hourly meter roll-ups, e-way bill import every 5 minutes, EMS for sites that only pull'],
  ['Dummy API hub', 'FastAPI on :9000', '30 imitation APIs with real formats, auth, latency, limits and outages; control room and WhatsApp simulator'],
], [1.2, 1.4, 3.6], { caption: 'Main components.' }));
add(H2('4.2 Two data flows'));
add(H3('One meter minute'));
add(['The site gateway publishes each meter (compressor, welding, paint, lighting, utilities), each asset (solar, battery, genset, flexible load), then the incomer, which closes the minute.',
  'The API assembles the frame. The twin does the EMS accounting and the naive twin, attributes energy to the parts on the line, raises alerts (contract demand, compressor idle draw) and streams a packet to the screen.',
  'Every 15 minutes the interval kWh per meter is written; every hour the roll-ups post to the ledger with idempotency keys.',
  'At each block boundary the controller asks for a plan; the API closes the previous block, decides the next and replies with set-points.'].map(Num('flowA')));
add(H3('One shop-floor entry'));
add(['A repeated idempotency key returns _duplicate_; nothing is posted twice.', 'Entries into a closed month are refused.', 'The live checks run (V12, V01, V10).',
  'A failing entry is stored as _held_ and excluded from emissions, passports and reports until someone decides it.', 'History checks (V01–V12 across months) are recomputed from the ledger; lines with an open blocking issue are excluded from reports.'].map(Num('flowB')));
add(H2('4.3 Tenancy and roles'));
add(P('Every tenant-owned row carries a tenant id, and one function decides whose data a caller may read. OEMs see only suppliers that consented and only their own parts; a request for another OEM\'s file returns 403.'));
add(Fig(fig('roles'), 'Roles and what each can see.'));
add(H2('4.4 Security and integrity'));
add(Tbl(['Control', 'How it works'], [
  ['Sign-in', 'One-time code by e-mail; session token per role; device keys for meters and gateways'],
  ['Idempotency', 'Every write carries an Idempotency-Key; e-way bills use the bill number, voice notes the audio hash, meter roll-ups the register and timestamp'],
  ['Holds, not deletes', 'Suspicious entries are held; corrections are reversals, never edits; months are closed by the owner'],
  ['Audit chain', 'Append-only table enforced by a database trigger; each row is SHA-256 chained to the previous one; one call verifies the whole chain'],
  ['Evidence', 'Photos, bills and voice notes are stored by content hash, so a re-used file is detected (V10)'],
  ['Consent', 'OEM access requires the supplier\'s consent; Account Aggregator data requires the customer\'s consent handle'],
  ['Secrets', 'API keys live in the environment, never in code; a real provider URL is never sent a dummy key'],
  ['Public pages', 'QR pages show only the passport or batch they were signed for; no login, no listing'],
], [1.3, 4.7], { boldFirst: true, caption: 'Security and integrity controls.' }));
add(H2('4.5 Deployment'));
add(Fig(fig('deploy'), 'Today the whole system runs on one laptop without Docker; phones on the same Wi-Fi join by scanning a QR. Production uses the same code in containers with managed PostgreSQL.'));

// ---------- 05 design
add(H1(5, 'Design: from sketch to product', 'Design-level thinking'));
add(Lead('We designed for the person with the least time and the most to lose from a bad number: the store keeper with a register in one hand. Everything else, from the dashboard to the passport, follows from making that entry easy and trustworthy.'));
add(Fig(fig('dt'), 'Our design-thinking loop.'));
add(H2('5.1 Design principles'));
add(Tbl(['Principle', 'What it means in the product'], [
  ['Don\'t change the floor', 'Registers remain the unit of truth. Phones, WhatsApp and APIs fill them; nobody learns a new concept'],
  ['Show the problem first', '"Held for review" is the loudest number on the home screen, and it is a link'],
  ['A number is never alone', 'Savings are shown against the naive twin; carbon against the previous month; API data with its source and freshness'],
  ['Bilingual by default', 'Hindi and English across the app; Hindi voice notes via Bhashini'],
  ['Honest states', 'Dummy vs live, cached vs fresh, held vs posted are always labelled'],
  ['One action per screen on the phone', 'Big targets, one hand, offline queue'],
], [1.6, 4.4], { boldFirst: true, caption: 'Design principles.' }));
add(H2('5.2 Low-fidelity prototype'));
add(P('We began with grey-box wireframes on paper to settle hierarchy before any visual design: what the owner sees first, how few steps a store keeper needs, and how a passport reads on a buyer\'s phone.'));
add(Fig(fig('lofi'), 'Low-fidelity wireframes: Live plant, phone capture, Energy and Part passport.'));
add(H2('5.3 High-fidelity prototype'));
add(P('The wireframes became a clickable React prototype, and then the production web app shown in Chapter 3. The same design system serves the desktop, the phone and the public QR pages.'));
add(Gallery([[shot('signin'), 'Sign-in with role picker'], [shot('live'), 'Live plant']], 'High-fidelity screens: sign-in and the live plant.'));
add(Gallery([[shot('connected'), 'Connected services'], [shot('credits'), 'Credits & BRSR']], 'High-fidelity screens: connected services and credits.'));
add(H2('5.4 Design system'));
const sw = [['Forest', C.g, 'Primary, actions, live'], ['Leaf', C.g2, 'Secondary, eyebrows'], ['Mint', C.mint, 'Success, renewable'], ['Amber', C.amber, 'Solar, warnings'], ['Sky', C.blue, 'Data, links, APIs'], ['Earth', C.brown, 'Genset, fuel'], ['Ink', C.ink, 'Text'], ['Alert', C.red, 'Held, errors']];
add(new Table({ width: { size: W, type: WidthType.DXA }, columnWidths: Array(8).fill(Math.floor(W / 8)), rows: [
  new TableRow({ children: sw.map(([, hex]) => new TableCell({ width: { size: Math.floor(W / 8), type: WidthType.DXA }, shading: { fill: hex, type: ShadingType.CLEAR, color: 'auto' }, borders: allBorders(C.white, 24), children: [new Paragraph({ children: [], spacing: { before: 500 } })] })) }),
  new TableRow({ children: sw.map(([n, hex, u]) => new TableCell({ width: { size: Math.floor(W / 8), type: WidthType.DXA }, borders: noBorders(), margins: { top: 60, left: 40 }, children: [
    new Paragraph({ children: [new TextRun({ text: n, bold: true, size: 17 })] }), new Paragraph({ children: [new TextRun({ text: '#' + hex, size: 15, color: C.mut })] }), new Paragraph({ children: [new TextRun({ text: u, size: 14, color: C.mut })] })] })) }),
] }));
add(Spacer(8));
add(P('Type is Inter throughout the product, with tabular figures for every number so columns line up. Cards, tags and tiles use one radius and one shadow; every status has one colour and one word, in both languages.'));

// ---------- 06 impact
add(H1(6, 'Impact', 'What changes for the customer'));
add(Lead('The EMS is measured against a twin of the same plant running without it, over the same 24 hours, with the same production and weather. The difference is the saving.'));
add(Fig(fig('impact'), `Measured on the demo plant over its last 24 h (simulated plant, real product code). Index: the plant without the EMS = 100.`));
add(Fig(fig('mix'), 'Where the plant\'s power came from in the same 24 hours, as the EMS dispatched it.'));
add(Tbl(['Measure', 'Without EMS', 'With CarbonKhata', 'Change'], [
  ['Energy cost (₹ per day)', N.costB, N.costA, { t: `−${N.cost}%`, bold: true, color: C.g }],
  ['CO₂ from power (kg per day)', N.kgB, N.kgA, { t: `−${N.kg}%`, bold: true, color: C.g }],
  ['Evening-peak import (kWh)', String(N.eveB), String(N.eveA), { t: `−${N.eve}%`, bold: true, color: C.g }],
  ['Peak demand (kW)', String(N.peakB), String(N.peakA), { t: `−${N.peak}%`, bold: true, color: C.g }],
], [2.4, 1.3, 1.4, 1], { caption: 'The same results as a table. Source: the product\'s energy twin (last 24 h).' }));
add(H2('What that could mean over a year'));
add(Kpis([
  ['₹' + (N.saveDay * 300 / 1e5).toFixed(1) + ' lakh', 'Energy cost avoided', `${inr(N.saveDay)} a day × 300 working days`],
  [(N.kgDay * 300 / 1000).toFixed(0) + ' t', 'CO₂ avoided', `${Math.round(N.kgDay).toLocaleString('en-IN')} kg a day × 300 days`],
  [`${N.peakB - N.peakA} kW`, 'Lower peak demand', 'room to cut contract demand charges'],
], 3));
add(Callout('How to read these numbers', [
  'This is an **illustrative extrapolation** of one simulated day, not a forecast for a particular plant. Real savings depend on the tariff, the solar and battery sizes, the production pattern, and access to the exchange and green open access.',
  'The calculation is shown next to each figure so it can be checked: daily difference × 300 working days.',
], 'a'));
add(H2('Beyond the power bill'));
add(Tbl(['For', 'Outcome'], [
  ['The plant', 'One ledger instead of spreadsheets per buyer; errors caught at entry; month close in a few clicks; a lower power bill'],
  ['The OEM', 'Supplier carbon per part with evidence behind it, instead of estimates; consent-based access'],
  ['The exporter', 'A CBAM-style embedded-emissions file per product, including precursor steel'],
  ['The lender', 'A green loan priced on savings verified by the ledger, with bank data shared through Account Aggregator'],
  ['The cluster', 'Pooled power through one trader, shared by-products, and a scoreboard of avoided CO₂'],
], [1.2, 4.8], { boldFirst: true, caption: 'Impact beyond energy.' }));

// ---------- 07 APIs
add(H1(7, 'External APIs and the cost-benefit analysis', 'Connections to the outside world'));
add(Lead(`We assessed 37 external systems a plant like ours would want to connect to. 31 have a usable API, and all 31 are integrated, each behind a dummy that behaves like the real service. 6 have no usable API at any price.`));
add(Kpis([['37', 'APIs assessed', 'across 9 categories'], ['31', 'Integrated', 'every one with a working dummy'], [String(tierCount('Go live now')), 'Go live now', 'cheap, high-value, ready'], ['6', 'No API', 'portals, PDFs or dashboards only', C.bg, C.mut]]));
add(Fig(fig('apimap'), 'The 31 integrations, grouped by what the user does with them.'));
add(H2('7.1 How we scored them'));
add(Bs(['**Benefit (1–5)**: how much the API changes the outcome for the plant, the OEM or the lender.', '**Cost + difficulty of access (1–5)**: 1 is free and open; 5 is a licence, a utility agreement or no API at all.',
  '**Priority**: _Go live now_ (high benefit, affordable), _Go live at pilot_ (worth it once a paying pilot or licence justifies it), _Keep optional_ (redundant or low value, kept behind the same interface), _No API_.']));
add(Fig(fig('portfolio'), 'The 37 APIs by category and priority.'));
add(Fig(fig('matrix'), 'Cost-benefit matrix. Top-left is where to spend first; the bottom-right is where to wait.'));
add(H2('7.2 The full catalogue'));
const prTone = { 'Go live now': { fill: C.mint2, color: C.g }, 'Go live at pilot': { fill: C.blue2, color: C.blue }, 'Keep optional': { fill: C.amb2, color: C.brown }, 'No API': { fill: C.bg, color: C.mut } };
add(Tbl(['API', 'Category', 'Access', 'Cost', 'B', 'C', 'Priority', 'What it powers'],
  CAT.map((c) => [{ t: c.name, bold: true }, c.cat, c.access, c.cost, { t: String(c.benefit), align: AlignmentType.CENTER }, { t: String(c.effort), align: AlignmentType.CENTER }, { t: c.priority, bold: true, ...prTone[c.priority] }, c.feature]),
  [1.6, 1.15, 1.2, 1.25, 0.32, 0.32, 0.95, 1.7], { size: 14, caption: 'All 37 APIs. B = benefit, C = cost + difficulty (1–5). Prices marked _verify_ could not be confirmed on a public page.' }));
add(H2('7.3 What going live costs'));
add(Tbl(['API', 'Pilot (1 plant)', 'Cluster (50 plants)', 'Note'], [
  ['Open-Meteo', 'Paid commercial plan (verify)', 'Same plan', 'One call an hour per site'],
  ['NASA POWER', '₹0', '₹0', 'Weekly per site, then cached'],
  ['Electricity Maps', '€0 on the CEA factor → about €4,500 a year for hourly carbon (verify)', 'Same, one zone', 'Optional: the product works on the CEA factor'],
  ['Climatiq', 'About €250 a month (verify)', 'Same', 'Cross-check only; can be dropped'],
  ['IEX via a trading member', 'Trader margin on traded kWh', 'Same', 'Not an API fee: the price of exchange access'],
  ['Smart-meter HES', 'Per DISCOM agreement', 'Same', 'The main dependency on the utility'],
  ['OpenADR 3', '₹0', '₹0', 'The DISCOM runs the VTN'],
  ['WhatsApp Cloud API', '≈ ₹0 (service replies are free)', '≈ ₹0 + business verification', 'Business-initiated templates are charged per message'],
  ['GSTIN / Udyam check', '≈ ₹5 per check', '≈ ₹250 for 50 suppliers', 'One-off per supplier, plus periodic re-checks'],
  ['FX (ECB)', '₹0', '₹0', ''],
  ['Modbus / MQTT', 'Gateway hardware', 'Same per plant', 'Already in the plan'],
], [1.3, 1.7, 1.4, 1.9], { size: 15, caption: 'Running cost of the "Go live now" set. Source: public price pages, late 2026.' }));
add(Callout('Cost-benefit verdict', [
  'The mandatory recurring spend for the first set is small: a weather plan plus per-call identity checks. The large items, Electricity Maps and Climatiq, are optional.',
  'The real gatekeeper is **access, not money**: the DISCOM\'s head-end system and demand-response server, and a trading member for the exchange. That is why the dummies matter: the product is ready the day access is granted, and switching is one setting per provider.',
]));
add(H2('7.4 The six with no API'));
add(P('Grid-India data, MERIT / Vidyut PRAVAH, Agmarknet (data.gov.in), FSSAI FoSCoS, the Verra / Gold Standard registries and the CCTS / India REC registry publish only portals, PDFs or dashboards. We do not scrape them. Where the data matters we take it another way: grid frequency from the plant\'s own meter, and registry submissions as documents. We will revisit them when an API is published.'));

// ---------- 08 real world
add(H1(8, 'Built for the real world', 'Latency, jitter, limits and outages'));
add(Lead('A demo that only works when every API answers in 50 ms proves nothing. So we built our dummy APIs to misbehave the way real ones do, and engineered the product to keep working when they do.'));
add(H2('8.1 Dummies that behave like the real thing'));
add(P('All 30 dummy APIs run in one hub on the demo laptop (port 9000). Each one reproduces its real provider\'s **request and response format**, **authentication scheme** (API key, bearer token, Basic-then-token login, GSP app-id and secret, consent handles), **error format**, **rate limit** and a **latency profile**. Switching to the real provider is one setting, its base URL and key; product code does not change.'));
add(Fig(fig('hub'), 'What happens to every request that reaches the dummy hub.'));
add(H2('8.2 Latency and jitter, modelled per provider'));
add(P('Real API latency is not an average; it has a long right tail. Each dummy samples its latency from a lognormal distribution fitted to that provider\'s median (p50) and 95th percentile (p95), so most calls are quick and a few are slow, exactly as in production. It also fails a small share of requests with 5xx errors or timeouts at the provider\'s own rate. These figures are **engineering assumptions** for a client in India over the public internet: providers do not publish them for the tiers we would use.'));
add(Fig(fig('latency'), 'Behaviour profile of the 30 dummy APIs: median, p95 and p99 latency, and failure rate per request.'));
add(Fig(fig('jitter'), 'Three latency distributions. The slow tail of the smart-meter head-end system is why its timeout is generous.'));
add(H2('8.3 A control room for bad days'));
add(P('The hub\'s control room switches any provider into a bad state while the product is running: **Outage** (every call returns 503), **Slow ×5** (latency multiplied by five), **Error burst 40%**, and **Maintenance 10 min** (a scheduled window). Rate limits answer 429 with a Retry-After header. Every call is logged so the effect can be watched live.'));
add(Shot('hub_admin', 'The hub\'s control room: each dummy API with its real format, live p50, p95, jitter, error and rate-limit counts, and its failure switches.'));
add(H2('8.4 How the product survives'));
add(Fig(fig('client'), 'The resilient client that wraps every external call.'));
add(H2('8.5 Measured: an outage, live'));
add(P(`We called the weather API through the product\'s client twice a second for ${Math.round(EXP[EXP.length - 1].t)} seconds and switched an outage on at 25 s and off at 50 s.`));
add(Fig(fig('experiment'), 'Every call in the run, by outcome and time taken. Measured on the demo laptop.'));
add(Tbl(['Phase', 'What happened', 'Measured'], [
  ['Healthy (0–25 s)', 'Calls answered with lognormal jitter', `${E.ok} answered in total · p50 ${E.p50} ms · p95 ${E.p95} ms`],
  ['Outage begins', 'Three calls failed after their retries', `${E.fail} failures, about 1.2 s each`],
  ['Circuit open', 'Calls failed fast instead of hanging; screens showed the last good value marked stale', `${E.circ} calls, each under ${E.cmax} ms`],
  ['Outage ends (50 s)', 'Circuit stayed open for its 60 s cool-down by design', 'no load on a recovering provider'],
  ['Recovery', 'A trial call succeeded; normal traffic resumed', `from about ${E.c1} s`],
], [1.2, 2.8, 2], { boldFirst: true, caption: `Outcome of ${E.n} calls. Nothing hung, and no write was left half-done.` }));
add(Callout('What a user sees', 'During an outage a card keeps its last good value, labelled as stale, and the EMS keeps planning on it. When the provider recovers, the label clears on its own. Nobody has to do anything.', 'b'));

// ---------- 09 quality, roadmap
add(H1(9, 'Quality, roadmap and open items', 'What is proven, and what is next'));
add(H2('9.1 Automated tests'));
add(Tbl(['Suite', 'Tests', 'What they prove'], [
  ['Product API', '75', 'Ledger rules, holds, idempotency, tenancy (OEM 403s), passports, EMS parity with the prototype, every one of the 30 providers through the client, e-way bill import posting once, WhatsApp voice (Hindi script or romanised) → Bhashini → ledger, green loan, a 502 with nothing written when a provider is down'],
  ['Dummy API hub', '15', 'Formats, auth failures, rate limits with Retry-After, outages and maintenance windows'],
  ['Web app', '3', 'Core screens render with live data'],
  ['Simulator', '2', 'Plant model and transport'],
], [1.1, 0.5, 4.4], { boldFirst: true, caption: '95 automated tests, all passing on the demo build.' }));
add(H2('9.2 From demo to a paying pilot'));
add(['**Go live now (weeks 1–4):** plug in real keys for the 11 "Go live now" providers; install the Modbus gateway; register the WhatsApp business number.',
  '**Utility access (weeks 2–8):** sign the DISCOM agreement for smart-meter data and demand response; onboard a trading member for exchange access.',
  '**Pilot connections (months 2–3):** e-way bills through a GSP, Bhashini, Account Aggregator registration as an FIU, Solcast and WattTime as the plant\'s needs justify.',
  '**Prove it (month 3):** one quarter of ledger and EMS data; the first OEM passports and a lender pack from real numbers.'].map(Num('road')));
add(H2('9.3 Open items, stated plainly'));
add(Tbl(['Item', 'Status'], [
  ['IEX and smart-meter HES formats', '**Assumed**: these schemas are not public. The dummies follow the published concepts (96 blocks; DLMS OBIS codes) and will be adjusted to the member and DISCOM specs'],
  ['Latency, jitter and failure rates', '**Assumed** per provider, explained in docs/api-integrations.md, and adjustable live in the control room'],
  ['Prices marked verify', 'Open-Meteo commercial plan, Electricity Maps, Climatiq, IMD access, GSP fees, Account Aggregator fees, Bhashini terms'],
  ['Energy savings', 'Measured on a simulated plant. A pilot is needed to measure them on a real one'],
  ['Six systems with no API', 'Revisit when CCTS and the India REC registry publish APIs'],
], [1.6, 4.4], { boldFirst: true, caption: 'What still needs verifying.' }));

// ---------- appendix
add(H1('A', 'Appendix: API reference', 'For technical evaluators'));
add(H2('A.1 Product endpoints for connected services'));
add(Tbl(['Method', 'Path', 'What it does'], [
  ['GET', '/connected/solar-forecast', 'Solcast P10/P50/P90 next to the Open-Meteo estimate'],
  ['GET', '/connected/marginal-emissions', 'WattTime percentile now and cleanest hours ahead'],
  ['GET', '/connected/weather-warnings', 'IMD district warnings, 5 days'],
  ['GET', '/connected/grid-mix', 'CEA installed capacity by source for the state'],
  ['GET', '/connected/exchanges', 'Day-ahead price on IEX, PXIL and HPX'],
  ['GET', '/connected/credit-prices', 'Carbonmark prices of comparable Indian credits'],
  ['GET', '/connected/meter-crosscheck', 'EcoStruxure meter vs the DISCOM smart meter'],
  ['GET', '/connected/machines', 'Machine states from the OPC UA server'],
  ['GET', '/connected/gateway', 'Site gateway shadow in AWS IoT Core'],
  ['POST', '/connected/meter-photo', 'Claude vision reads a kWh register (suggestion only)'],
  ['POST', '/connected/voice-note', 'Hindi voice note → Bhashini → register entry'],
  ['POST', '/connected/certificate', 'Document AI reads a mill test certificate'],
  ['GET', '/connected/ewaybills', 'Inbound e-way bills against the plant\'s GSTIN'],
  ['POST', '/connected/ewaybills/import', 'Post HR-steel bills as receipts, once each'],
  ['POST', '/connected/freight', 'Trip carbon: ULIP vehicle data + Carbon Interface'],
  ['GET', '/connected/company', 'MCA company master data'],
  ['POST', '/connected/green-loan', 'Account Aggregator consent → bank summary → OCEN offers'],
  ['GET', '/connected/lab-results', 'LIMS results for a material lot'],
  ['GET', '/connected/products', 'GS1 DataKart records and Digital Links'],
], [0.6, 2, 3.4], { size: 15, caption: 'All paths are under /api/v1. A provider failure returns 502 with the reason, and nothing is written.' }));
add(H2('A.2 Behaviour profile of every dummy API'));
const authName = (a) => (a === 'None' ? 'none' : a.replace(/[()']/g, '').replace('header, ', 'header: ').replace('token, ', 'token: '));
add(Tbl(['Provider', 'Auth', 'p50', 'p95', 'Fail %', 'Rate limit', 'Real service'],
  PROF.map((p) => [{ t: p.name, bold: true }, authName(p.auth), `${p.p50} ms`, `${p.p95} ms`, `${p.fail}%`, p.rl ? `${p.rl[0]} / ${p.rl[1]} s` : '—', p.real]),
  [1.8, 0.9, 0.55, 0.6, 0.5, 0.7, 2], { size: 13, caption: 'Profiles are engineering assumptions and can be changed live in the control room.' }));
add(H2('A.3 Glossary'));
add(Tbl(['Term', 'Meaning'], [
  ['BRSR', 'Business Responsibility and Sustainability Report (SEBI); Principle 6 covers environment'],
  ['CBAM', 'EU Carbon Border Adjustment Mechanism: embedded emissions of imported goods such as steel'],
  ['DISCOM', 'Electricity distribution company'], ['EMS', 'Energy management system'], ['HES', 'Head-end system that collects smart-meter data'],
  ['IEX, PXIL, HPX', 'Indian power exchanges. DAM = day-ahead market; RTM = real-time market'], ['OpenADR', 'Open standard for automated demand response between a utility and a site'],
  ['Account Aggregator', 'RBI-regulated, consent-based sharing of financial data'], ['OCEN', 'Open Credit Enablement Network for small-business lending'],
  ['GSP', 'GST Suvidha Provider: licensed access to the e-way bill and e-invoice systems'], ['p50 / p95', 'Median and 95th-percentile latency'],
  ['Circuit breaker', 'Stops calling a failing service for a cool-down period so calls fail fast'], ['Idempotency key', 'A unique key per write so a retry never posts twice'],
], [1.4, 4.6], { boldFirst: true }));
add(Spacer(20));
add(P('_CarbonKhata · Product documentation v1.0 · December 2026. All companies, people and figures are fictional demo data._', { align: AlignmentType.CENTER, run: { color: C.mut, size: 16 } }));

// ================================================================= document
const numbering = { config: [
  { reference: 'bul', levels: [{ level: 0, format: LevelFormat.BULLET, text: '•', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 260 } }, run: { color: C.g2 } } },
    { level: 1, format: LevelFormat.BULLET, text: '–', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 800, hanging: 260 } } } }] },
  ...['flowA', 'flowB', 'road'].map((r) => ({ reference: r, levels: [{ level: 0, format: LevelFormat.DECIMAL, text: '%1.', alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 420, hanging: 300 } }, run: { bold: true, color: C.g } } }] })),
] };
const styles = {
  default: { document: { run: { font: FONT, size: 20, color: C.ink } } },
  paragraphStyles: [
    { id: 'Title', name: 'Title', basedOn: 'Normal', next: 'Normal', run: { font: FONT, size: 52, bold: true, color: C.ink }, paragraph: { spacing: { before: 0, after: 160 }, keepNext: true } },
    { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true, run: { font: FONT, size: 48, bold: true, color: C.ink }, paragraph: { spacing: { before: 0, after: 80 }, keepNext: true, outlineLevel: 0 } },
    { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true, run: { font: FONT, size: 30, bold: true, color: C.g }, paragraph: { spacing: { before: 320, after: 120 }, keepNext: true, outlineLevel: 1 } },
    { id: 'Heading3', name: 'Heading 3', basedOn: 'Normal', next: 'Normal', quickFormat: true, run: { font: FONT, size: 23, bold: true, color: C.ink }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 2 } },
  ],
};
const page = { size: { width: 11906, height: 16838 } };
const header = new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT, children: [new TextRun({ text: 'CarbonKhata', bold: true, color: C.g, size: 15 }), new TextRun({ text: '  ·  Product documentation', color: C.mut, size: 15 })] })] });
const footer = new Footer({ children: [new Paragraph({ border: { top: { style: BorderStyle.SINGLE, size: 4, color: C.line, space: 6 } }, tabStops: [{ type: 'right', position: W }],
  children: [new TextRun({ text: 'Demo data · all companies and figures are fictional', color: C.mut, size: 14 }), new TextRun({ children: ['\t', PageNumber.CURRENT], color: C.g, bold: true, size: 16 })] })] });

const doc = new Document({
  creator: 'CarbonKhata', title: 'CarbonKhata Product Documentation', description: 'Product documentation v1.0', styles, numbering,
  sections: [
    { properties: { page: { ...page, margin: { top: 0, bottom: 0, left: 0, right: 0, header: 0, footer: 0 } } },
      children: [new Paragraph({ spacing: { before: 0, after: 0, line: 240 }, children: [new ImageRun({ type: 'jpg', data: fs.readFileSync(`${S}/fig/cover.jpg`), transformation: { width: 794, height: 1123 }, floating: { horizontalPosition: { relative: D.HorizontalPositionRelativeFrom.PAGE, offset: 0 }, verticalPosition: { relative: D.VerticalPositionRelativeFrom.PAGE, offset: 0 }, behindDocument: true, allowOverlap: true, lockAnchor: true } })] })] },
    { properties: { page: { ...page, margin: { top: 1080, bottom: 1000, left: 1080, right: 1080, header: 500, footer: 480 }, pageNumbers: { start: 2 } } },
      headers: { default: header }, footers: { default: footer }, children: body },
  ],
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync(OUT, b); console.log('wrote', OUT, (b.length / 1e6).toFixed(1), 'MB', 'figures', figN, 'tables', tabN); });
