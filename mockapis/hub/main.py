"""CarbonKhata mock API hub: local stand-ins for every external API the product calls.

Run: python -m mockapis.hub.main   (port 9000; admin dashboard at /_admin, WhatsApp simulator at /_whatsapp)

Each provider keeps the real service's path layout, auth header, JSON shape and error format, and behaves like
it on the wire: lognormal latency with a long tail (jitter), random 5xx and timeouts, per-key rate limits (429 +
Retry-After) and outages you can switch on from the admin page. Swap a base URL in .env to go live.
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response

from . import chaos, models as M
from .profiles import KEYS, PROFILES, TOKENS

app = FastAPI(title="CarbonKhata mock API hub", version="1.0.0", docs_url="/_admin/docs", openapi_url="/_admin/openapi.json", redoc_url=None,
              description="Local imitations of 30 external APIs CarbonKhata integrates (exchange, grid, utility, weather, carbon, KYB, tax, finance, messaging, language, OCR, plant protocols), in their real formats with realistic latency, jitter, rate limits and outages.")
SIM_URL = (os.environ.get("SIM_CONTROL_URL") or "http://127.0.0.1:5175")
WEBHOOK_URL = (os.environ.get("WHATSAPP_WEBHOOK_URL") or "http://127.0.0.1:8000/api/v1/integrations/whatsapp/webhook")
APP_SECRET = (os.environ.get("WHATSAPP_APP_SECRET") or "mock-wa-app-secret")
IST = M.IST


ERR_FMT: dict = {}   # provider-specific error bodies registered by extra.py


# ============================================================ shared gate: auth → outage → rate limit → latency/errors
def _err(pid: str, status: int, msg: str, code: str = "") -> JSONResponse:
    """Each provider's own error body."""
    if pid == "open_meteo":
        body = {"error": True, "reason": msg}
    elif pid == "cashfree":
        typ = {400: "validation_error", 401: "authentication_error", 429: "rate_limit_error"}.get(status, "internal_error")
        body = {"type": typ, "code": code or {401: "authentication_failed", 429: "too_many_requests_per_operation", 503: "verification_failed"}.get(status, "api_error"), "message": msg,
                "error": {"ref_id": secrets.randbelow(10**7)}}
    elif pid == "whatsapp":
        c = {401: 190, 429: 130429}.get(status, 131000 if status >= 500 else 100)
        body = {"error": {"message": msg, "type": "OAuthException" if status == 401 else "GraphMethodException", "code": c, "fbtrace_id": secrets.token_hex(8)}}
    elif pid == "openadr":
        body = {"type": "about:blank", "title": {401: "Unauthorized", 429: "Too Many Requests", 404: "Not Found", 400: "Bad Request"}.get(status, "Service Unavailable"), "status": status, "detail": msg}
    elif pid == "climatiq":
        body = {"error": {401: "unauthorized", 429: "too_many_requests", 400: "bad_request"}.get(status, "internal_server_error"), "error_code": code or None, "message": msg}
    elif pid == "nasa_power":
        body = {"detail": msg}
    elif pid in ("electricitymaps", "fx"):
        body = {"message": msg} if pid == "fx" else {"error": msg}
    elif pid in ERR_FMT:
        body = ERR_FMT[pid](status, msg)
    else:  # iex, hes and other assumed formats
        body = {"error": {"code": code or str(status), "message": msg}}
    headers = {}
    if status == 429:
        headers["Retry-After"] = "30"
    return JSONResponse(body, status_code=status, headers=headers)


def _auth(pid: str, req: Request) -> tuple[bool, str]:
    kind = PROFILES[pid]["auth"]
    h = req.headers
    if kind is None:
        return True, req.client.host if req.client else "anon"
    if kind == "auth-token":
        k = h.get("auth-token", "")
        return k == KEYS[pid], k
    if kind == "x-client-id":
        cid, sec = h.get("x-client-id", ""), h.get("x-client-secret", "")
        return (cid, sec) == KEYS[pid], cid
    if isinstance(kind, tuple):            # ("header", name): key in a named header; ("token", name): issued token in a header
        v = h.get(kind[1], "").removeprefix("Bearer ").strip()
        return (v in TOKENS.get(pid, ())) if kind[0] == "token" else v == KEYS[pid], v
    tok = h.get("authorization", "").removeprefix("Bearer ").strip()
    ok = tok == KEYS[pid] or tok in TOKENS.get(pid, ()) or (pid == "openadr" and tok in ISSUED_TOKENS) or (pid == "openadr" and tok == "mock-bl-token")
    return ok, tok


async def gate(pid: str, req: Request) -> Optional[JSONResponse]:
    t0 = time.perf_counter()
    ok, key = _auth(pid, req)
    if not ok:
        r = _err(pid, 401, "Invalid or missing credentials", "authentication_failed")
        chaos.record(pid, req.url.path, 401, (time.perf_counter() - t0) * 1000)
        return r
    outcome, delay = chaos.decide(pid, key)
    if outcome == "down":
        await asyncio.sleep(delay)
        r = _err(pid, 503, "Service temporarily unavailable (maintenance or outage)")
    elif outcome == "429":
        r = _err(pid, 429, "Rate limit exceeded. Slow down and retry after the indicated time.")
        r.headers["Retry-After"] = str(max(1, int(delay)))
    elif outcome == "timeout":
        await asyncio.sleep(delay)  # the client's timeout fires first
        r = _err(pid, 504, "Upstream timeout")
    elif outcome == "5xx":
        await asyncio.sleep(delay)
        r = _err(pid, 502 if pid in ("hes", "nasa_power") else 500, "Internal error, please retry")
    else:
        await asyncio.sleep(delay)
        req.state.t0 = t0
        return None
    chaos.record(pid, req.url.path, r.status_code, (time.perf_counter() - t0) * 1000)
    return r


def done(pid: str, req: Request, body, status: int = 200, headers: dict | None = None) -> Response:
    chaos.record(pid, req.url.path, status, (time.perf_counter() - req.state.t0) * 1000)
    if isinstance(body, Response):
        return body
    return JSONResponse(body, status_code=status, headers=headers)


# ============================================================ Open-Meteo
OM_VARS = {"shortwave_radiation": "W/m²", "direct_radiation": "W/m²", "diffuse_radiation": "W/m²", "cloud_cover": "%", "temperature_2m": "°C"}


@app.get("/open-meteo/v1/forecast", tags=["Open-Meteo"])
async def om_forecast(req: Request, latitude: float, longitude: float, hourly: str = "", timezone: str = "GMT", forecast_days: int = 7, past_days: int = 0):
    if (r := await gate("open_meteo", req)):
        return r
    vars_ = [v for x in req.query_params.getlist("hourly") for v in x.split(",") if v]
    bad = [v for v in vars_ if v not in OM_VARS]
    if bad:
        return done("open_meteo", req, {"error": True, "reason": f"Cannot initialize WeatherVariable from invalid String value {bad[0]} for key hourly"}, 400)
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180 or not 0 <= forecast_days <= 16:
        return done("open_meteo", req, {"error": True, "reason": "Parameter out of range"}, 400)
    tz_off = 19800 if timezone in ("Asia/Kolkata", "auto") else 0
    start = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=tz_off)).date() - dt.timedelta(days=past_days)
    times, cols = [], {v: [] for v in vars_}
    for i in range((forecast_days + past_days) * 24):
        t = dt.datetime.combine(start, dt.time()) + dt.timedelta(hours=i)
        times.append(t.strftime("%Y-%m-%dT%H:%M"))
        loc_h = (t.hour + (0 if tz_off else 5.5)) % 24
        cloud = M.cloud_at(t.date(), t.hour, latitude, longitude)
        ghi = 980 * M.sun_at(loc_h) * (1 - 0.65 * cloud / 100)
        val = {"shortwave_radiation": round(ghi, 1), "direct_radiation": round(ghi * (0.82 - 0.6 * cloud / 100), 1), "diffuse_radiation": round(ghi * (0.18 + 0.6 * cloud / 100), 1),
               "cloud_cover": round(cloud), "temperature_2m": round(17 + 11 * M.sun_at(loc_h) + 3 * M.h01("t", t.date().isoformat()), 1)}
        for v in vars_:
            cols[v].append(val[v])
    body = {"latitude": round(latitude, 4), "longitude": round(longitude, 4), "generationtime_ms": round(0.05 + 0.3 * M.h01(time.time()), 4), "utc_offset_seconds": tz_off,
            "timezone": "Asia/Kolkata" if tz_off else "GMT", "timezone_abbreviation": "IST" if tz_off else "GMT", "elevation": 135.0,
            "hourly_units": {"time": "iso8601", **{v: OM_VARS[v] for v in vars_}}, "hourly": {"time": times, **cols}}
    return done("open_meteo", req, body)


# ============================================================ Electricity Maps v3 (schema: verify against your portal)
def _em_point(zone: str, t: dt.datetime, now: dt.datetime) -> dict:
    return {"zone": zone, "carbonIntensity": M.carbon_intensity(zone, t), "datetime": t.strftime("%Y-%m-%dT%H:%M:%S.000Z"), "updatedAt": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "createdAt": (t - dt.timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "emissionFactorType": "lifecycle", "isEstimated": True, "estimationMethod": "TIME_SLICER_AVERAGE"}


@app.get("/electricitymaps/v3/carbon-intensity/latest", tags=["Electricity Maps"])
async def em_latest(req: Request, zone: str = "IN-EA"):
    if (r := await gate("electricitymaps", req)):
        return r
    if zone not in M.ZONES:
        return done("electricitymaps", req, {"error": f"Zone '{zone}' does not exist or is not available on your plan."}, 404)
    now = dt.datetime.now(dt.timezone.utc)
    return done("electricitymaps", req, _em_point(zone, now.replace(minute=0, second=0, microsecond=0), now))


@app.get("/electricitymaps/v3/carbon-intensity/history", tags=["Electricity Maps"])
async def em_history(req: Request, zone: str = "IN-EA"):
    if (r := await gate("electricitymaps", req)):
        return r
    if zone not in M.ZONES:
        return done("electricitymaps", req, {"error": f"Zone '{zone}' does not exist or is not available on your plan."}, 404)
    now = dt.datetime.now(dt.timezone.utc)
    top = now.replace(minute=0, second=0, microsecond=0)
    return done("electricitymaps", req, {"zone": zone, "history": [_em_point(zone, top - dt.timedelta(hours=23 - i), now) for i in range(24)]})


# ============================================================ IEX member API (schema not public: our assumed design)
SEG = {"DAM": "dam", "GDAM": "gdam", "RTM": "rtm"}


@app.get("/iex/api/v1/markets/{segment}/prices", tags=["IEX (assumed schema)"])
async def iex_prices(segment: str, req: Request, date: str):
    if (r := await gate("iex", req)):
        return r
    seg = segment.upper()
    if seg not in SEG:
        return done("iex", req, {"error": {"code": "INVALID_SEGMENT", "message": "segment must be DAM, GDAM or RTM"}}, 400)
    try:
        d = dt.date.fromisoformat(date)
    except ValueError:
        return done("iex", req, {"error": {"code": "INVALID_DATE", "message": "date must be YYYY-MM-DD"}}, 400)
    day = M.exchange_day((d - dt.date(1970, 1, 1)).days)
    blocks = []
    for b, x in enumerate(day):
        mcp = round(x[SEG[seg]] * 1000, 2)  # ₹/MWh, as the exchange publishes
        mcv = round(1800 + 900 * M.sun_at(b / 4) + 400 * M.h01(seg, date, b), 2)
        blocks.append({"block": b + 1, "timeSlot": f"{b // 4:02d}:{(b % 4) * 15:02d}-{(b + 1) // 4 % 24:02d}:{((b + 1) % 4) * 15:02d}", "purchaseBidMW": round(mcv * 1.18, 2),
                       "sellBidMW": round(mcv * 1.42, 2), "mcvMW": mcv, "mcpRsMWh": mcp})
    return done("iex", req, {"market": seg, "deliveryDate": date, "currency": "INR", "unit": "Rs/MWh", "region": "A1-A2 (unconstrained)", "publishedAt": dt.datetime.now(IST).isoformat(), "blocks": blocks})


# ============================================================ Smart-meter head-end system (DLMS / OBIS over REST, assumed)
_hes_reg = {"kwh": 4_812_300.0, "t": time.time()}


async def _sim_incomer() -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            r = await c.get(f"{SIM_URL}/sim/devices/incomer")
            return r.json() if r.status_code == 200 else None
    except httpx.HTTPError:
        return None


@app.get("/hes/api/v1/meters/{meter_id}/registers", tags=["Smart-meter HES (assumed schema)"])
async def hes_registers(meter_id: str, req: Request):
    if (r := await gate("hes", req)):
        return r
    if meter_id not in ("incomer", "DLMS-INCOMER-0001"):
        return done("hes", req, {"error": {"code": "METER_NOT_FOUND", "message": f"Meter {meter_id} is not mapped to this consumer"}}, 404)
    d = await _sim_incomer()
    if d and d.get("register") is not None:   # the HES reads the same physical meter the plant feed comes from
        kwh, kw, ts, comm = d["register"], d.get("value") or 0, d.get("clock"), "OK"
        _hes_reg.update(kwh=kwh, t=time.time())
    else:
        kw = 280.0
        _hes_reg["kwh"] += kw * (time.time() - _hes_reg["t"]) / 3600
        _hes_reg["t"] = time.time()
        kwh, ts, comm = _hes_reg["kwh"], None, "STALE"
    read_at = (dt.datetime(1970, 1, 1) + dt.timedelta(milliseconds=ts)).replace(tzinfo=IST).isoformat() if ts else dt.datetime.now(IST).isoformat()
    pf = 0.945
    body = {"meterId": "DLMS-INCOMER-0001", "serialNumber": "VBW23HT0001", "meterType": "HT CT/PT, DLMS-COSEM (IS 15959)", "readAt": read_at,
            "registers": [{"obis": "1.0.1.8.0.255", "name": "Active energy import (+A)", "value": round(kwh, 1), "unit": "kWh", "scaler": 0},
                          {"obis": "1.0.9.8.0.255", "name": "Apparent energy import", "value": round(kwh / pf, 1), "unit": "kVAh", "scaler": 0},
                          {"obis": "1.0.1.7.0.255", "name": "Instantaneous active power", "value": round(kw, 2), "unit": "kW", "scaler": 0},
                          {"obis": "1.0.13.7.0.255", "name": "Power factor", "value": pf, "unit": "", "scaler": -3}],
            "communication": {"status": comm, "channel": "RF mesh → DCU → HES", "lastSeen": read_at}}
    return done("hes", req, body)


# ============================================================ Cashfree Verification (GSTIN v2, Udyam)
_ref = {"n": 3_400_000}
_seen_vid: set[str] = set()


def _nref() -> int:
    _ref["n"] += 1
    return _ref["n"]


@app.post("/cashfree/verification/gstin", tags=["Cashfree"])
async def cf_gstin(req: Request):
    if (r := await gate("cashfree", req)):
        return r
    try:
        b = await req.json()
    except json.JSONDecodeError:
        b = {}
    g = str(b.get("GSTIN", "")).strip().upper()
    if not g:
        return done("cashfree", req, _err("cashfree", 400, "GSTIN is missing in the request", "GSTIN_missing"))
    import re
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", g):
        return done("cashfree", req, _err("cashfree", 400, "GSTIN : should be a valid GSTIN", "GSTIN_value_invalid"))
    if not M.gstin_with_checksum(g[:14]) == g or g[:2] not in M.STATES:
        return done("cashfree", req, {"reference_id": _nref(), "GSTIN": g, "message": "GSTIN Doesn't Exist"})
    state, city, pin = M.STATES[g[:2]]
    name = M.NAMES[int(M.h01("n", g) * len(M.NAMES))]
    form = M.FORMS[int(M.h01("f", g) * len(M.FORMS))]
    legal = f"{name.upper()} {'PRIVATE LIMITED' if form.startswith('Private') else 'LLP' if 'Liability' in form else ''}".strip()
    reg = dt.date(2017, 7, 1) + dt.timedelta(days=int(M.h01("d", g) * 2500))
    addr = {"building_name": "", "street": "Industrial Area Phase 2", "location": f"{city} Industrial Estate", "building_number": f"Plot {int(M.h01('p', g) * 400) + 1}",
            "district": city, "state": state, "city": city, "flat_number": "", "latitude": "", "longitude": "", "pincode": pin}
    body = {"reference_id": _nref(), "GSTIN": g, "legal_name_of_business": legal, "trade_name_of_business": name.upper(), "center_jurisdiction": f"Commissionerate - {city}",
            "state_jurisdiction": f"State - {state}, Circle - {city}-II", "date_of_registration": reg.isoformat(), "constitution_of_business": form,
            "taxpayer_type": "Regular", "gst_in_status": "Cancelled" if M.h01("c", g) < 0.07 else "Active", "last_update_date": (reg + dt.timedelta(days=900)).isoformat(),
            "nature_of_business_activities": ["Factory / Manufacturing", "Supplier of Services"],
            "principal_place_address": f"{addr['building_number']}, {addr['street']}, {addr['location']}, {city}, {state}, {pin}", "principal_place_split_address": addr,
            "additional_address_array": [], "valid": True, "message": "GSTIN Exists"}
    return done("cashfree", req, body)


@app.post("/cashfree/verification/udyam", tags=["Cashfree"])
async def cf_udyam(req: Request):
    if (r := await gate("cashfree", req)):
        return r
    try:
        b = await req.json()
    except json.JSONDecodeError:
        b = {}
    vid, u = str(b.get("verification_id", "")), str(b.get("udyam", "")).strip().upper()
    import re
    if not vid:
        return done("cashfree", req, _err("cashfree", 400, "verification_id is missing in the request", "verification_id_missing"))
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,50}", vid):
        return done("cashfree", req, _err("cashfree", 400, "verification_id : invalid value", "verification_id_value_invalid"))
    if vid in _seen_vid:
        return done("cashfree", req, _err("cashfree", 409, "verification_id already exists", "verification_id_already_exists"))
    _seen_vid.add(vid)
    empty = {k: None for k in ("udyam_number", "enterprise_name", "organization_type", "major_activity", "social_category", "date_of_incorporation", "date_of_commencement",
                               "date_of_udyam_registration", "enterprise_type", "classification_year", "classification_date", "udyam_certificate_url", "split_address", "dic", "msme_di")}
    if not re.fullmatch(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}", u) or u.endswith("0000000"):
        return done("cashfree", req, {"verification_id": vid, "reference_id": _nref(), "status": "UDYAM_NOT_FOUND", **empty, "classification_history": [], "unit_locations": [], "nic_codes": []})
    kind = "Micro" if M.h01("k", u) < 0.55 else "Small" if M.h01("k", u) < 0.9 else "Medium"
    inc = dt.date(2005, 1, 1) + dt.timedelta(days=int(M.h01("i", u) * 6000))
    body = {"verification_id": vid, "reference_id": _nref(), "status": "UDYAM_IS_CANCELLED" if M.h01("x", u) < 0.04 else "SUCCESS", "udyam_number": u,
            "enterprise_name": f"{M.NAMES[int(M.h01('n', u) * len(M.NAMES))].upper()} (DEMO)", "organization_type": "Private Limited Company", "major_activity": "Manufacturing",
            "social_category": "General", "date_of_incorporation": inc.isoformat(), "date_of_commencement": inc.isoformat(), "date_of_udyam_registration": "2021-03-12",
            "enterprise_type": kind, "classification_year": "2025-26", "classification_date": "2025-05-14", "udyam_certificate_url": None,
            "classification_history": [{"serial_number": 1, "classification_year": "2025-26", "enterprise_type": kind, "classification_date": "2025-05-14"}],
            "split_address": {"flat": "Plot 14", "building": "", "village": "", "block": "", "street": "Industrial Area", "city": "Adityapur", "district": "Saraikela Kharsawan",
                              "state": "JHARKHAND", "pincode": "832109", "mobile": "98XXXXXX10", "email": "a****@example.com"},
            "unit_locations": [{"unit_name": "Unit 1", "flat": "Plot 14", "city": "Adityapur", "state": "JHARKHAND", "pincode": "832109"}],
            "nic_codes": [{"serial_number": 1, "nic_2_digit": "29", "nic_2_description": "Manufacture of motor vehicles, trailers and semi-trailers", "nic_4_digit": "2920",
                           "nic_4_description": "Manufacture of bodies (coachwork) for motor vehicles", "nic_5_digit": "29201", "nic_5_description": "Manufacture of bodies for motor vehicles",
                           "activity": "Manufacturing", "date": "2021-03-12"}],
            "dic": "SARAIKELA-KHARSAWAN", "msme_di": "RANCHI"}
    return done("cashfree", req, body)


# ============================================================ OpenADR 3.0 VTN (DISCOM demand response)
ISSUED_TOKENS: set[str] = set()
OA_CLIENTS = {"vbw-ven": "mock-ven-secret", "discom-bl": "mock-bl-secret"}   # OAuth2 client-credentials registered on the VTN
BL_TOKENS: set[str] = {"mock-bl-token"}   # tokens held by the business-logic role (the DISCOM), which may create events
OA_BASE = "/openadr/openadr3/3.0.1"
PROGRAM = {"id": "prg-sd-industrial-dr", "createdDateTime": "2026-04-01T00:00:00Z", "modificationDateTime": "2026-04-01T00:00:00Z", "objectType": "PROGRAM",
           "programName": "SD-IND-DR-2026", "programLongName": "State DISCOM industrial demand response (demo)", "retailerName": "State DISCOM (demo)",
           "retailerLongName": "State DISCOM (fictional)", "programType": "LOAD_REDUCTION", "country": "IN", "principalSubdivision": "JH", "timeZoneOffset": "PT5H30M",
           "intervalPeriod": {"start": "2026-04-01T00:00:00+05:30", "duration": "P1Y"}, "programDescriptions": [{"URL": "https://example.invalid/dr-programme"}],
           "bindingEvents": False, "localPrice": False, "payloadDescriptors": [{"objectType": "EVENT_PAYLOAD_DESCRIPTOR", "payloadType": "IMPORT_CAPACITY_LIMIT", "units": "KW"}],
           "targets": [{"type": "GROUP", "values": ["ADITYAPUR-HT"]}]}
EVENTS: list[dict] = []


@app.post(f"{OA_BASE}/auth/token", tags=["OpenADR 3"])
async def oa_token(req: Request):
    form = dict((await req.form()).items()) if "form" in req.headers.get("content-type", "") else {}
    basic = req.headers.get("authorization", "")
    cid, csec = form.get("client_id", ""), form.get("client_secret", "")
    if basic.startswith("Basic "):
        cid, _, csec = base64.b64decode(basic[6:]).decode().partition(":")
    if form.get("grant_type", "client_credentials") != "client_credentials" or OA_CLIENTS.get(cid) != csec:
        return JSONResponse({"error": "invalid_client"}, status_code=401)
    t = secrets.token_urlsafe(24)
    ISSUED_TOKENS.add(t)
    if cid == "discom-bl":
        BL_TOKENS.add(t)
    return {"access_token": t, "token_type": "Bearer", "expires_in": 3600, "scope": "read_all write_reports"}


@app.get(f"{OA_BASE}/programs", tags=["OpenADR 3"])
async def oa_programs(req: Request):
    if (r := await gate("openadr", req)):
        return r
    return done("openadr", req, [PROGRAM])


@app.get(f"{OA_BASE}/events", tags=["OpenADR 3"])
async def oa_events(req: Request, programID: Optional[str] = None, skip: int = 0, limit: int = 50):
    if (r := await gate("openadr", req)):
        return r
    ev = [e for e in EVENTS if not programID or e["programID"] == programID]
    return done("openadr", req, ev[skip:skip + limit])


@app.post(f"{OA_BASE}/events", tags=["OpenADR 3"])
async def oa_create_event(req: Request):
    """Business-logic role (the DISCOM) creates a demand-response event. VENs see it on their next poll."""
    if (r := await gate("openadr", req)):
        return r
    if req.headers.get("authorization", "")[7:] not in BL_TOKENS:
        return done("openadr", req, {"type": "about:blank", "title": "Forbidden", "status": 403, "detail": "Only the business-logic (VTN operator) role may create events"}, 403)
    b = await req.json()
    mins = int(b.get("minutes", 45))
    start = dt.datetime.now(IST)
    nowz = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ev = {"id": f"evt-{uuid.uuid4().hex[:10]}", "createdDateTime": nowz, "modificationDateTime": nowz, "objectType": "EVENT", "programID": PROGRAM["id"],
          "eventName": b.get("eventName", "Evening peak load reduction"), "priority": 1, "targets": PROGRAM["targets"],
          "payloadDescriptors": PROGRAM["payloadDescriptors"], "intervalPeriod": {"start": start.isoformat(timespec="seconds"), "duration": f"PT{mins}M", "randomizeStart": "PT0S"},
          "intervals": [{"id": 0, "payloads": [{"type": "IMPORT_CAPACITY_LIMIT", "values": [b.get("limitKw", 300)]}]}],
          "x-plantMinutes": mins}
    EVENTS.insert(0, ev)
    del EVENTS[50:]
    return done("openadr", req, ev, 201)


@app.post(f"{OA_BASE}/reports", tags=["OpenADR 3"])
async def oa_report(req: Request):
    if (r := await gate("openadr", req)):
        return r
    b = await req.json()
    return done("openadr", req, {**b, "id": f"rpt-{uuid.uuid4().hex[:8]}", "objectType": "REPORT", "createdDateTime": dt.datetime.now(dt.timezone.utc).isoformat()}, 201)


# ============================================================ NASA POWER
def _power_header(start: str, end: str, api: str) -> dict:
    return {"title": "NASA/POWER Source Native Resolution " + api, "api": {"version": "v2.5.22", "name": f"POWER {api} API"},
            "sources": ["SYN1DEG", "CERES"], "fill_value": -999.0, "time_standard": "LST", "start": start, "end": end}


@app.get("/nasa-power/api/temporal/climatology/point", tags=["NASA POWER"])
async def np_clim(req: Request, latitude: float, longitude: float, parameters: str = "ALLSKY_SFC_SW_DWN", community: str = "RE", format: str = "JSON"):
    if (r := await gate("nasa_power", req)):
        return r
    if "ALLSKY_SFC_SW_DWN" not in parameters.upper():
        return done("nasa_power", req, {"detail": f"Parameter(s) not supported by this mock: {parameters}"}, 422)
    body = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [longitude, latitude, 135.2]},
            "properties": {"parameter": {"ALLSKY_SFC_SW_DWN": M.climatology(latitude)}}, "header": _power_header("2001", "2020", "Climatology"), "messages": [],
            "parameters": {"ALLSKY_SFC_SW_DWN": {"units": "kW-hr/m^2/day", "longname": "All Sky Surface Shortwave Downward Irradiance"}},
            "times": {"data": round(0.4 + 1.2 * M.h01(time.time()), 3), "process": round(0.02 + 0.05 * M.h01(1, time.time()), 3)}}
    return done("nasa_power", req, body)


@app.get("/nasa-power/api/temporal/daily/point", tags=["NASA POWER"])
async def np_daily(req: Request, latitude: float, longitude: float, start: str, end: str, parameters: str = "ALLSKY_SFC_SW_DWN", community: str = "RE"):
    if (r := await gate("nasa_power", req)):
        return r
    try:
        d0, d1 = dt.datetime.strptime(start, "%Y%m%d").date(), dt.datetime.strptime(end, "%Y%m%d").date()
    except ValueError:
        return done("nasa_power", req, {"detail": "start/end must be YYYYMMDD"}, 422)
    clim = M.climatology(latitude)
    vals, d = {}, d0
    while d <= d1 and len(vals) < 3700:
        m = list(clim)[d.month - 1]
        vals[d.strftime("%Y%m%d")] = -999.0 if (dt.date.today() - d).days < 4 else round(clim[m] * (0.7 + 0.6 * M.h01("ghi", d.isoformat())), 2)
        d += dt.timedelta(days=1)
    body = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [longitude, latitude, 135.2]}, "properties": {"parameter": {"ALLSKY_SFC_SW_DWN": vals}},
            "header": _power_header(start, end, "Daily"), "messages": [], "parameters": {"ALLSKY_SFC_SW_DWN": {"units": "kW-hr/m^2/day", "longname": "All Sky Surface Shortwave Downward Irradiance"}},
            "times": {"data": 1.1, "process": 0.04}}
    return done("nasa_power", req, body)


# ============================================================ FX (Frankfurter-style ECB reference)
@app.get("/fx/latest", tags=["FX"])
async def fx_latest(req: Request, base: str = "EUR", symbols: str = "INR"):
    if (r := await gate("fx", req)):
        return r
    today = dt.date.today()
    d = today - dt.timedelta(days=max(0, today.weekday() - 4))  # ECB publishes on working days only
    eur_inr = round(97.4 + 1.6 * (M.h01("fx", d.isoformat()) - 0.5), 4)
    rates = {"INR": eur_inr, "USD": round(1.08 + 0.02 * (M.h01("u", d.isoformat()) - 0.5), 4)}
    if base.upper() != "EUR":
        return done("fx", req, {"message": "this mock supports base=EUR only"}, 422)
    return done("fx", req, {"amount": 1.0, "base": "EUR", "date": d.isoformat(), "rates": {s: rates[s] for s in symbols.upper().split(",") if s in rates}})


# ============================================================ Climatiq
CQ_FACTORS = {
    "electricity-supply_grid-source_supplier_mix": dict(name="Electricity supplied from grid", unit_type="Energy", per="kWh", f=0.716, region="IN", source="CEA (mock value)", category="Electricity"),
    "metals-type_steel_section": dict(name="Steel section, BF-BOF route", unit_type="Weight", per="kg", f=2.3, region="IN", source="worldsteel-style average (mock value)", category="Metals"),
    "fuel-type_diesel-fuel_use_stationary": dict(name="Diesel, stationary combustion", unit_type="Volume", per="l", f=2.68, region="IN", source="IPCC 2006 (mock value)", category="Fuel"),
}
UNIT = {"kWh": 1, "MWh": 1000, "kg": 1, "t": 1000, "l": 1}


@app.post("/climatiq/data/v1/estimate", tags=["Climatiq"])
async def cq_estimate(req: Request):
    if (r := await gate("climatiq", req)):
        return r
    b = await req.json()
    ef = b.get("emission_factor") or {}
    f = CQ_FACTORS.get(ef.get("activity_id", ""))
    if not f:
        return done("climatiq", req, {"error": "bad_request", "error_code": "no_emission_factors_found", "message": "No emission factors found for the given query."}, 400)
    p = b.get("parameters") or {}
    qty_key = {"Energy": "energy", "Weight": "weight", "Volume": "volume"}[f["unit_type"]]
    if qty_key not in p:
        return done("climatiq", req, {"error": "bad_request", "error_code": "invalid_parameters", "message": f"Expected parameter '{qty_key}'"}, 400)
    unit = p.get(f"{qty_key}_unit", f["per"])
    qty = float(p[qty_key]) * UNIT.get(unit, 1)
    co2e = qty * f["f"]
    body = {"co2e": round(co2e, 4), "co2e_unit": "kg", "co2e_calculation_method": "ar5", "co2e_calculation_origin": "source",
            "emission_factor": {"name": f["name"], "activity_id": ef["activity_id"], "id": hashlib.md5(ef["activity_id"].encode()).hexdigest()[:24], "access_type": "public",
                                "source": f["source"], "source_dataset": "mock", "year": 2024, "region": f["region"], "category": f["category"], "source_lca_activity": "unknown",
                                "data_quality_flags": []},
            "constituent_gases": {"co2e_total": round(co2e, 4), "co2e_other": None, "co2": round(co2e * 0.985, 4), "ch4": round(co2e * 0.0004, 6), "n2o": round(co2e * 0.00005, 6)},
            "activity_data": {"activity_value": float(p[qty_key]), "activity_unit": unit}, "audit_trail": "enabled"}
    return done("climatiq", req, body)


# ============================================================ WhatsApp Cloud API (Graph) + phone simulator
MEDIA_DIR = Path(os.environ.get("MOCK_MEDIA_DIR", Path(__file__).resolve().parent / "_media"))
MEDIA: dict[str, dict] = {}
CHAT: list[dict] = []
PHONE_NUMBER_ID = "109876543210123"


@app.post("/whatsapp/v21.0/{phone_number_id}/messages", tags=["WhatsApp Cloud API"])
async def wa_send(phone_number_id: str, req: Request):
    if (r := await gate("whatsapp", req)):
        return r
    b = await req.json()
    if b.get("messaging_product") != "whatsapp" or not b.get("to"):
        return done("whatsapp", req, {"error": {"message": "(#100) Invalid parameter", "type": "OAuthException", "code": 100, "fbtrace_id": secrets.token_hex(8)}}, 400)
    mid = f"wamid.{base64.b32encode(secrets.token_bytes(15)).decode().rstrip('=')}"
    CHAT.append({"dir": "out", "to": b["to"], "text": (b.get("text") or {}).get("body", ""), "t": time.time(), "id": mid})
    del CHAT[:-80]
    return done("whatsapp", req, {"messaging_product": "whatsapp", "contacts": [{"input": b["to"], "wa_id": b["to"]}], "messages": [{"id": mid}]})


@app.get("/whatsapp/v21.0/{media_id}", tags=["WhatsApp Cloud API"])
async def wa_media_meta(media_id: str, req: Request):
    if (r := await gate("whatsapp", req)):
        return r
    m = MEDIA.get(media_id)
    if not m:
        return done("whatsapp", req, {"error": {"message": "Unsupported get request.", "type": "GraphMethodException", "code": 100, "fbtrace_id": secrets.token_hex(8)}}, 400)
    tok = secrets.token_urlsafe(12)
    m["url_tokens"][tok] = time.time() + 300  # media URL valid for 5 minutes
    host = f"{req.url.scheme}://{req.url.netloc}"
    return done("whatsapp", req, {"messaging_product": "whatsapp", "url": f"{host}/whatsapp/media-download/{media_id}?tk={tok}", "mime_type": m["mime"], "sha256": m["sha256"],
                                  "file_size": m["size"], "id": media_id})


@app.get("/whatsapp/media-download/{media_id}", tags=["WhatsApp Cloud API"])
async def wa_media_dl(media_id: str, tk: str, req: Request):
    if (r := await gate("whatsapp", req)):
        return r
    m = MEDIA.get(media_id)
    if not m or m["url_tokens"].get(tk, 0) < time.time():
        return done("whatsapp", req, Response(status_code=404))
    return done("whatsapp", req, Response(content=Path(m["path"]).read_bytes(), media_type=m["mime"]))


@app.post("/_whatsapp/send", tags=["WhatsApp simulator"])
async def wa_sim_send(from_: str = Form("919800000001", alias="from"), name: str = Form("Ramesh"), text: str = Form(""), image: UploadFile | None = File(None),
                      voice: str = Form(""), audio: UploadFile | None = File(None)):
    """Simulates the operator's phone: builds the exact webhook Meta would POST, signs it, and delivers it to CarbonKhata."""
    ts = str(int(time.time()))
    msg: dict = {"from": from_, "id": f"wamid.{secrets.token_hex(12)}", "timestamp": ts}
    if image is not None and image.filename:
        data = await image.read()
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        mid = str(10**15 + secrets.randbelow(9 * 10**15))
        p = MEDIA_DIR / f"{mid}{Path(image.filename).suffix or '.jpg'}"
        p.write_bytes(data)
        MEDIA[mid] = {"path": str(p), "mime": image.content_type or "image/jpeg", "sha256": base64.b64encode(hashlib.sha256(data).digest()).decode(), "size": len(data), "url_tokens": {}}
        msg.update(type="image", image={"caption": text, "mime_type": MEDIA[mid]["mime"], "sha256": MEDIA[mid]["sha256"], "id": mid})
    elif voice or (audio is not None and audio.filename):
        # a voice note: the operator speaks (in Hindi) what is typed; the hub remembers it so the Bhashini mock "hears" it
        data = await audio.read() if (audio is not None and audio.filename) else b"OggS" + secrets.token_bytes(1800)
        MEDIA_DIR.mkdir(parents=True, exist_ok=True)
        mid = str(10**15 + secrets.randbelow(9 * 10**15))
        p = MEDIA_DIR / f"{mid}.ogg"
        p.write_bytes(data)
        MEDIA[mid] = {"path": str(p), "mime": "audio/ogg; codecs=opus", "sha256": base64.b64encode(hashlib.sha256(data).digest()).decode(), "size": len(data), "url_tokens": {}}
        if text:
            extra.TRANSCRIPTS[hashlib.sha256(data).hexdigest()] = text
        msg.update(type="audio", audio={"mime_type": "audio/ogg; codecs=opus", "sha256": MEDIA[mid]["sha256"], "id": mid, "voice": True})
    else:
        msg.update(type="text", text={"body": text})
    payload = {"object": "whatsapp_business_account", "entry": [{"id": "WABA-DEMO-001", "changes": [{"value": {
        "messaging_product": "whatsapp", "metadata": {"display_phone_number": "919000000000", "phone_number_id": PHONE_NUMBER_ID},
        "contacts": [{"profile": {"name": name}, "wa_id": from_}], "messages": [msg]}, "field": "messages"}]}]}
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    CHAT.append({"dir": "in", "from": from_, "text": text, "image": msg.get("type") == "image", "voice": msg.get("type") == "audio", "t": time.time(), "id": msg["id"]})
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(WEBHOOK_URL, content=raw, headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig})
        delivered = r.status_code
    except httpx.HTTPError as e:
        delivered = f"failed: {type(e).__name__}"
    return {"delivered": delivered, "message_id": msg["id"]}


@app.get("/_whatsapp/chat", tags=["WhatsApp simulator"])
async def wa_sim_chat():
    return CHAT[-40:]


@app.get("/_whatsapp", response_class=HTMLResponse, include_in_schema=False)
async def wa_sim_page():
    return (Path(__file__).parent / "whatsapp.html").read_text(encoding="utf-8")


# ============================================================ admin
@app.get("/_admin/api/providers", tags=["admin"])
async def admin_providers():
    return [chaos.stats(p) for p in PROFILES]


@app.patch("/_admin/api/providers/{pid}", tags=["admin"])
async def admin_patch(pid: str, req: Request):
    """{down, slow, error_rate, timeout_rate, p50, p95, maintenance_minutes, reset}"""
    if pid not in PROFILES:
        return JSONResponse({"error": "unknown provider"}, status_code=404)
    b = await req.json()
    s = chaos.STATE[pid]
    if b.get("reset"):
        p = PROFILES[pid]
        s.update(down=False, slow=1.0, error_rate=p["err5xx"], timeout_rate=p["timeout"], p50=p["p50"], p95=p["p95"], maintenance=None)
    for k in ("down", "slow", "error_rate", "timeout_rate", "p50", "p95"):
        if k in b:
            s[k] = b[k]
    if b.get("maintenance_minutes"):
        s["maintenance"] = (time.time(), time.time() + 60 * float(b["maintenance_minutes"]))
    return chaos.stats(pid)


@app.get("/_admin/api/log", tags=["admin"])
async def admin_log():
    return list(chaos.LOG)[:120]


@app.get("/_admin", response_class=HTMLResponse, include_in_schema=False)
@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def admin_page():
    return (Path(__file__).parent / "admin.html").read_text(encoding="utf-8")


from . import extra  # noqa: E402  (the other 20 providers)

extra.register(app, gate, done, _sim_incomer, ERR_FMT)


def main():
    import uvicorn
    uvicorn.run(app, host=(os.environ.get("MOCK_HOST") or "0.0.0.0"), port=int(os.environ.get("MOCK_PORT") or "9000"), log_level="warning")


if __name__ == "__main__":
    main()
