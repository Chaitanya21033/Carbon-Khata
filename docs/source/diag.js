const { chromium } = require('playwright');
(async () => {
  const [,, html, out] = process.argv;
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1700, height: 1000 }, deviceScaleFactor: 2 });
  await p.goto('file://' + html);
  await p.waitForTimeout(400);
  for (const el of await p.$$('.d')) {
    const id = await el.getAttribute('id');
    await el.screenshot({ path: `${out}/${id}.png` });
    console.log(id);
  }
  await b.close();
})();
