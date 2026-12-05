"""Behaviour profiles of the real APIs we imitate.

Latency, jitter, error and downtime numbers are ENGINEERING ASSUMPTIONS for a client in India calling the
service over the public internet (or a VPN for utility/exchange links). No vendor publishes these figures for
the free/standard tiers we would use; see docs/api-integrations.md §6 for the reasoning behind each one.
Every value can be changed live from the hub's admin page (http://localhost:9000/_admin).
"""
PROFILES = {
    # id: base latency (lognormal: p50 / p95 in ms), error rates, rate limit, auth, documented facts
    "open_meteo":   dict(name="Open-Meteo forecast", p50=180, p95=650, err5xx=0.003, timeout=0.002, rl=(600, 60), auth=None,
                         fmt="JSON (columnar arrays: hourly.time[], hourly.<var>[])", real="https://api.open-meteo.com/v1/forecast"),
    "electricitymaps": dict(name="Electricity Maps v3", p50=220, p95=800, err5xx=0.005, timeout=0.003, rl=(30, 60), auth="auth-token",
                         fmt="JSON object per zone; history = {zone, history:[…24 hourly]}", real="https://api.electricitymap.org/v3"),
    "iex":          dict(name="IEX member API (format assumed)", p50=120, p95=450, err5xx=0.004, timeout=0.004, rl=(120, 60), auth="bearer",
                         fmt="JSON, 96 fifteen-minute blocks per segment (DAM/G-DAM/RTM) — member API, schema not public", real="members only, via a trading member"),
    "hes":          dict(name="Smart-meter head-end system (DLMS/OBIS over REST)", p50=900, p95=3500, err5xx=0.01, timeout=0.02, rl=(60, 60), auth="bearer",
                         fmt="JSON with DLMS OBIS codes (1.0.1.8.0.255 = active import kWh)", real="DISCOM / AMISP HES (no public consumer API)"),
    "cashfree":     dict(name="Cashfree Verification (GSTIN, Udyam)", p50=650, p95=2400, err5xx=0.01, timeout=0.005, rl=(60, 60), auth="x-client-id",
                         fmt="JSON; errors {type, code, message}", real="https://api.cashfree.com/verification"),
    "openadr":      dict(name="OpenADR 3.0 VTN (DISCOM demand response)", p50=150, p95=500, err5xx=0.004, timeout=0.003, rl=(240, 60), auth="bearer",
                         fmt="JSON per OpenADR 3 OpenAPI (programs, events, reports)", real="DISCOM's VTN (where the utility supports OpenADR 3)"),
    "nasa_power":   dict(name="NASA POWER", p50=1800, p95=6500, err5xx=0.02, timeout=0.01, rl=(30, 60), auth=None,
                         fmt="GeoJSON Feature; properties.parameter.<PARAM>.{date|month: value}", real="https://power.larc.nasa.gov/api"),
    "whatsapp":     dict(name="WhatsApp Cloud API (Graph)", p50=300, p95=1100, err5xx=0.004, timeout=0.003, rl=(80, 1), auth="bearer",
                         fmt="Graph JSON; inbound via signed webhook; media URL valid 5 min", real="https://graph.facebook.com/v21.0"),
    "fx":           dict(name="FX reference rate (Frankfurter / ECB)", p50=200, p95=700, err5xx=0.003, timeout=0.002, rl=(120, 60), auth=None,
                         fmt="JSON {amount, base, date, rates{}}", real="https://api.frankfurter.app (RBI/FBIL publish no API)"),
    "climatiq":     dict(name="Climatiq estimate", p50=350, p95=1200, err5xx=0.005, timeout=0.003, rl=(60, 60), auth="bearer",
                         fmt="JSON {co2e, co2e_unit, emission_factor{…}, constituent_gases{…}}", real="https://api.climatiq.io/data/v1"),
}

# Accepted demo credentials (the product's .env uses these against the mock hub)
KEYS = {
    "electricitymaps": "mock-emaps-key",
    "iex": "mock-iex-token",
    "hes": "mock-hes-token",
    "cashfree": ("mock-client-id", "mock-client-secret"),
    "openadr": "mock-ven-token",
    "whatsapp": "mock-wa-token",
    "climatiq": "mock-climatiq-key",
}

# ---- second wave: the other 20 integrable APIs (Tier 2 and Tier 3 in docs/api-integrations.md) ----
def _p(name, p50, p95, err, to, rl, auth, fmt, real):
    return dict(name=name, p50=p50, p95=p95, err5xx=err, timeout=to, rl=rl, auth=auth, fmt=fmt, real=real)


PROFILES.update({
    "solcast":   _p("Solcast rooftop forecast", 400, 1500, .005, .003, (60, 60), "bearer", "JSON {forecasts:[{pv_estimate, pv_estimate10, pv_estimate90, period_end, period}]}", "https://api.solcast.com.au"),
    "watttime":  _p("WattTime v3 (marginal emissions)", 300, 1100, .005, .003, (3000, 300), "bearer", "JSON {data:[{point_time, value}], meta:{region, signal_type, units}}; token from /login (Basic)", "https://api.watttime.org"),
    "bhashini":  _p("Bhashini pipeline (ASR + translation)", 1200, 4500, .02, .01, (30, 60), ("header", "authorization"), "JSON {pipelineResponse:[{taskType, output:[{source, target}]}]}", "https://dhruva-api.bhashini.gov.in/services/inference/pipeline"),
    "ewaybill":  _p("E-way bill via GSP (NIC EWB API)", 800, 3000, .02, .01, (60, 60), ("token", "authtoken"), "JSON {status, data:[{ewbNo, ewayBillDate, genGstin, docNo, itemList[], vehicleNo, transDistance}]} (GSP-decrypted; NIC itself returns encrypted data)", "NIC e-way bill API through a GSP"),
    "aa":        _p("Account Aggregator (ReBIT FIU APIs)", 700, 2500, .01, .005, (60, 60), ("header", "client_api_key"), "JSON per ReBIT: /Consent, /Consent/handle, /FI/request, /FI/fetch (FI data encrypted; mock adds a decrypted summary)", "A licensed AA, through Sahamati's network"),
    "ocen":      _p("OCEN 4.0 lender (loan offers)", 900, 3000, .01, .005, (30, 60), "bearer", "JSON (simplified OCEN 4.0): loanApplication + offers[]", "Lender's OCEN endpoints"),
    "carbonmark": _p("Carbonmark (credit prices)", 350, 1200, .005, .003, (60, 60), "bearer", "JSON [{key, name, country, methodologies, vintage, price, supply}]", "https://v18.api.carbonmark.com"),
    "imd":       _p("IMD district warnings", 600, 2500, .02, .01, (30, 60), None, "JSON array per district {Obj_id, Date, District, Day_1..Day_5, Day1_Color..}", "https://mausam.imd.gov.in/api (IP-whitelisted)"),
    "cea":       _p("CEA data (installed capacity)", 700, 2600, .02, .01, (30, 60), None, "JSON {asOn, unit:'MW', data:[{source, capacity}]} (assumed)", "CEA data portal API"),
    "docai":     _p("Google Document AI (form parser)", 1500, 5000, .005, .003, (120, 60), "bearer", "JSON {document:{text, entities:[{type, mentionText, confidence}], pages}}", "https://documentai.googleapis.com/v1"),
    "lims":      _p("Lab LIMS (results API)", 500, 1800, .01, .005, (60, 60), "bearer", "JSON [{sampleId, lot, tests:[{name, result, unit, limit, status}]}] (assumed)", "Per-lab LIMS integration"),
    "pxil":      _p("PXIL / HPX member price feed", 250, 900, .006, .004, (60, 60), "bearer", "JSON {exchange, market, blocks:[{block, priceRsMWh, volumeMW}]} (assumed)", "Members only"),
    "carboninterface": _p("Carbon Interface (freight estimate)", 400, 1400, .005, .003, (60, 60), "bearer", "JSON:API {data:{id, type:'estimate', attributes:{carbon_kg, ...}}}", "https://www.carboninterface.com/api/v1"),
    "ecostruxure": _p("Schneider EcoStruxure PME (partner API)", 600, 2200, .01, .005, (60, 60), "bearer", "JSON {source, measurements:[{name, value, unit, timestamp, quality}]} (assumed)", "Schneider partner API"),
    "opcua":     _p("OPC UA server via REST gateway", 80, 300, .005, .002, (600, 60), "bearer", "OPC UA JSON encoding: {results:[{value:{type, body}, statusCode, sourceTimestamp}]}", "Plant OPC UA server (LAN)"),
    "awsiot":    _p("AWS IoT Core (device shadow)", 120, 450, .003, .002, (100, 1), "bearer", "JSON shadow {state:{reported, desired}, metadata, version, timestamp}; real calls are SigV4-signed", "https://<endpoint>.iot.<region>.amazonaws.com"),
    "claude":    _p("Claude Messages API (vision)", 2500, 7000, .01, .005, (50, 60), ("header", "x-api-key"), "JSON {id, type:'message', content:[{type:'text', text}], stop_reason, usage}", "https://api.anthropic.com/v1"),
    "ulip":      _p("ULIP (VAHAN vehicle data)", 900, 3500, .02, .01, (30, 60), "bearer", "JSON {response:[{responseStatus, response}], error, code, message}", "https://www.ulip.dpiit.gov.in/ulip/v1.0.0"),
    "mca":       _p("MCA company master (via provider)", 1000, 3500, .01, .005, (60, 60), ("header", "x-api-key"), "JSON {cin, company_name, company_status, directors[]} (provider format, assumed)", "Through a KYB provider"),
    "gs1":       _p("GS1 India DataKart (GTIN lookup)", 500, 1800, .01, .005, (60, 60), "bearer", "JSON {gtin, brandName, productDescription, netContent, gpcCategory, digitalLink} (assumed)", "GS1 India DataKart"),
})
KEYS.update({pid: f"mock-{pid}-key" for pid in ("solcast", "bhashini", "aa", "ocen", "carbonmark", "docai", "lims", "pxil", "carboninterface", "ecostruxure", "opcua", "awsiot", "claude", "mca", "gs1")})
KEYS.update({"watttime": ("ck-demo", "mock-watttime-pass"), "ewaybill": ("mock-gsp-appid", "mock-gsp-secret"), "ulip": ("ck-demo", "mock-ulip-pass")})
TOKENS: dict[str, set] = {}   # tokens issued by login endpoints (WattTime, e-way bill GSP, ULIP, OpenADR)
