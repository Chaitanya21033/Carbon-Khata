"""All 37 APIs assessed: one source for the document's tables and charts.
benefit / effort are qualitative scores (1 low – 5 high) from the cost-benefit analysis; effort = cost + access difficulty."""
import json, sys
G, P, O, N = "Go live now", "Go live at pilot", "Keep optional", "No API"
# (name, category, hub pid, access, cost, benefit, effort, priority, product feature)
C = [
 ("IEX member API (DAM, G-DAM, RTM)", "Power market & grid", "iex", "Licence (trading member)", "Trader margin; no API fee published", 5, 4, G, "EMS prices every 15-min block; pool bid book"),
 ("PXIL / HPX", "Power market & grid", "pxil", "Licence (members)", "Not published", 2, 4, O, "Exchange comparison card"),
 ("CEA data API", "Power market & grid", "cea", "Open / key (verify)", "Free", 2, 1, P, "State grid-mix card"),
 ("Grid-India data", "Power market & grid", None, "No API (PDF reports)", "Free", 2, 5, N, "Frequency read at the plant's own meter instead"),
 ("MERIT / Vidyut PRAVAH", "Power market & grid", None, "No API (dashboards)", "Free", 1, 5, N, "—"),
 ("DISCOM smart meter (HES)", "Power market & grid", "hes", "Utility agreement", "Per DISCOM", 5, 4, G, "Utility-grade kWh register in the ledger"),
 ("OpenADR 3 (DR)", "Power market & grid", "openadr", "Open standard; utility VTN", "Free spec", 4, 3, G, "DR calls reach the EMS automatically"),
 ("Open-Meteo", "Weather & solar", "open_meteo", "Open (commercial plan)", "Paid plan for commercial use (verify)", 4, 1, G, "48-h solar forecast for the EMS"),
 ("NASA POWER", "Weather & solar", "nasa_power", "Open, no key", "Free", 3, 1, G, "Solar resource & expected yield"),
 ("IMD warnings", "Weather & solar", "imd", "Registration / IP whitelist", "Free (verify)", 3, 2, P, "Heat-wave & storm warnings card"),
 ("Solcast", "Weather & solar", "solcast", "Key; commercial by quote", "Quote", 3, 3, P, "P10/P50/P90 forecast vs Open-Meteo"),
 ("Electricity Maps", "Carbon factors", "electricitymaps", "Key", "≈ €4,500/yr per signal (verify)", 3, 3, G, "Live grid gCO₂/kWh"),
 ("WattTime", "Carbon factors", "watttime", "Key; licence for full data", "Quote", 3, 3, P, "Marginal-emissions card, cleanest hours"),
 ("Climatiq", "Carbon factors", "climatiq", "Key", "≈ €250/month (verify)", 2, 2, G, "Factor cross-check"),
 ("Carbon Interface", "Carbon factors", "carboninterface", "Key", "Free tier", 2, 1, O, "Trip carbon (with ULIP)"),
 ("Modbus TCP / MQTT", "Plant data", None, "Open protocols", "Gateway hardware", 5, 2, G, "Core meter ingest (MQTT / HTTP)"),
 ("Schneider EcoStruxure", "Plant data", "ecostruxure", "Partner", "Licence", 2, 4, O, "Second-meter cross-check"),
 ("OPC UA", "Plant data", "opcua", "Open protocol", "Free", 2, 3, O, "Machine-states card"),
 ("AWS IoT Core / Azure IoT Hub", "Plant data", "awsiot", "Key, pay as you go", "Usage-based", 2, 2, O, "Gateway shadow card"),
 ("Claude vision", "Capture & language", "claude", "Key", "Per token", 3, 2, O, "Meter photo reader (fallback)"),
 ("Document AI / Textract", "Capture & language", "docai", "Key", "Per page (verify)", 3, 2, P, "Mill test certificate reader"),
 ("WhatsApp Cloud API", "Capture & language", "whatsapp", "Key + business verification", "Service replies free", 5, 2, G, "Entries, photos, voice notes on WhatsApp"),
 ("Bhashini", "Capture & language", "bhashini", "Registration + approval", "Unclear (verify)", 4, 3, P, "Hindi voice note → entry"),
 ("GSTIN + Udyam check", "Identity, tax & logistics", "cashfree", "Key (KYB)", "≈ ₹5 per check", 4, 1, G, "Onboarding verification"),
 ("GST e-invoice / e-way bill", "Identity, tax & logistics", "ewaybill", "Via GSP", "GSP fees (verify)", 5, 3, P, "Steel receipts posted from e-way bills"),
 ("ULIP (VAHAN)", "Identity, tax & logistics", "ulip", "Registration", "Free (verify)", 2, 3, O, "Truck class & fuel for trip carbon"),
 ("MCA company data", "Identity, tax & logistics", "mca", "Via providers", "Per call", 2, 2, O, "Company check card"),
 ("Account Aggregator", "Finance", "aa", "Licence (FIU)", "≈ ₹5–15 per fetch (third-party est.)", 4, 4, P, "Green-loan consent & bank summary"),
 ("OCEN", "Finance", "ocen", "Lender partners", "Partner", 3, 4, O, "Loan offers on verified savings"),
 ("Reference FX (ECB)", "Finance", "fx", "Open", "Free", 3, 1, G, "EUR→INR on CBAM files"),
 ("Verra / Gold Standard", "Carbon markets", None, "No official API", "Free", 2, 5, N, "—"),
 ("CCTS / India REC registry", "Carbon markets", None, "No public API yet", "n/a", 3, 5, N, "Revisit when published"),
 ("Carbonmark", "Carbon markets", "carbonmark", "Key", "Fees on trades (verify)", 3, 2, P, "Credit market prices card"),
 ("GS1 DataKart / Digital Link", "FMCG", "gs1", "Membership", "Membership fee", 2, 3, O, "Product master & pack QR"),
 ("FSSAI FoSCoS", "FMCG", None, "No public API", "Free", 2, 5, N, "—"),
 ("Agmarknet (data.gov.in)", "FMCG", None, "No API for the dataset", "Free", 1, 5, N, "—"),
 ("Lab LIMS", "FMCG", "lims", "Per-lab integration", "Per lab", 3, 3, P, "Lab results per lot"),
]
out = [dict(name=a, cat=b, pid=c, access=d, cost=e, benefit=f, effort=g, priority=h, feature=i) for a, b, c, d, e, f, g, h, i in C]
assert len(out) == 37 and sum(1 for x in out if x["priority"] != N) == 31
json.dump(out, open(sys.argv[1], "w"), ensure_ascii=False, indent=1)
print({p: sum(1 for x in out if x["priority"] == p) for p in (G, P, O, N)})
