const { chromium, devices } = require('playwright');
const OUT = process.argv[2];
const API = 'http://localhost:8000/api/v1';
async function token(email) {
  const r = await fetch(`${API}/auth/otp/request`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ email }) });
  const code = (await r.json()).devCode;
  const v = await fetch(`${API}/auth/otp/verify`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ email, code }) });
  return (await v.json()).token;
}
(async () => {
  const b = await chromium.launch();
  const shot = async (ctxOpts, url, file, tok, wait = 4500, act) => {
    const ctx = await b.newContext(ctxOpts);
    if (tok) await ctx.addInitScript((t) => { localStorage.setItem('ck_token', t); }, tok);
    const p = await ctx.newPage();
    await p.goto(url, { waitUntil: 'domcontentloaded' });
    await p.waitForTimeout(wait);
    if (act) await act(p);
    await p.screenshot({ path: `${OUT}/${file}.png`, fullPage: false });
    await ctx.close();
    console.log('ok', file);
  };
  const D = { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 };
  const priya = await token('priya@vardhan.example');
  const owner = await token('owner@vardhan.example');
  const ramesh = await token('ramesh@vardhan.example');
  const meena = await token('meena@annapurna.example');
  const oem = await token('esg@oem-a.example');
  const coord = await token('coordinator@adityapur.example');
  await shot(D, 'http://localhost:5173/', 'signin', null, 2500);
  await shot(D, 'http://localhost:5173/#/live', 'live', priya);
  await shot(D, 'http://localhost:5173/#/energy', 'energy', priya, 6000);
  await shot(D, 'http://localhost:5173/#/energy', 'energy_lower', priya, 6000, async (p) => { await p.mouse.wheel(0, 1300); await p.waitForTimeout(800); });
  await shot(D, 'http://localhost:5173/#/parts', 'parts', priya);
  await shot(D, 'http://localhost:5173/#/credits', 'credits', owner);
  await shot(D, 'http://localhost:5173/#/cluster', 'cluster', coord, 5000);
  await shot(D, 'http://localhost:5173/#/capture', 'capture_desktop', priya);
  await shot(D, 'http://localhost:5173/#/connected', 'connected', priya, 9000);
  await shot(D, 'http://localhost:5173/#/connected', 'connected_lower', priya, 9000, async (p) => { await p.mouse.wheel(0, 1400); await p.waitForTimeout(3000); });
  await shot(D, 'http://localhost:5173/#/live', 'sources', priya, 3000, async (p) => { await p.getByRole('button', { name: 'Data sources' }).first().click(); await p.waitForTimeout(2500); });
  await shot(D, 'http://localhost:5173/#/batches', 'batches', meena, 5000);
  await shot(D, 'http://localhost:5173/#/suppliers', 'oem', oem, 5000);
  await shot({ ...devices['iPhone 13'] }, 'http://localhost:5173/#/capture', 'phone_capture', ramesh, 4500);
  await shot({ ...devices['iPhone 13'] }, 'http://localhost:9000/_whatsapp', 'phone_whatsapp', null, 2500);
  await shot(D, 'http://localhost:9000/_admin', 'hub_admin', null, 4500);
  await shot(D, 'http://localhost:5174/', 'controls', null, 4000);
  await shot(D, 'http://localhost:5174/#/devices', 'devices', null, 4000);
  await b.close();
})();
