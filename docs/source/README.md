# Sources of the product documentation

How `docs/CarbonKhata_Product_Documentation.docx` and `docs/CarbonKhata_5min_Walkthrough_Script.pdf` were built, so they can be regenerated after the product changes. `<work>` is any scratch folder.

1. `catalog.py <work>`: the 37-API catalogue (benefit, cost, priority) → `<work>/catalog.json`.
2. `experiment.py <work>`: calls the weather API through the product client for ~105 s with an outage switched on at 25 s and off at 50 s (needs the hub on :9000) → `<work>/experiment.json`.
3. Save `GET /api/v1/energy/twin` (signed in) as `<work>/twin.json` once the simulated plant has run a full day.
4. `charts.py <work>` and `impact.py <work>` (matplotlib): portfolio, cost-benefit matrix, latency, jitter, outage experiment, impact and energy mix → `<work>/fig/`.
5. `node shots.js <work>/shots` (Playwright, full stack running): product screenshots. `node diag.js diagrams.html <work>/fig`: architecture and process diagrams, wireframes. `cover.html` is the cover.
6. `node doc.js <work> <out.docx>` (docx npm package): assembles the Word document. `python script.py <out.pdf>` (reportlab): the walkthrough script.

Energy figures in the document are measured on the simulated demo plant; latency and failure profiles are engineering assumptions (see `docs/api-integrations.md`).
