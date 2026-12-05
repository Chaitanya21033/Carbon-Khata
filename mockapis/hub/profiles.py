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
