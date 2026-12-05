"""The second wave of external APIs (Tier 2 and Tier 3 in docs/api-integrations.md), on the same resilient client.

Configuration: <PID>_URL plus <PID>_KEY (or _USER/_PASSWORD) in the environment or .env. When the URL is empty the
provider points at the local dummy-API hub with the hub's demo credentials; a real URL never receives a mock credential.
Every function raises ProviderError on failure; the router turns that into a clear fallback answer.
"""
from __future__ import annotations

import base64
import datetime as dt
import os
import re
import statistics
import time
from typing import Any, Callable, Optional

from dotenv import dotenv_values

from ..config import ROOT, settings
from . import integrations as I
from .integrations import PROVIDERS, Provider, ProviderError, _cache, cached

_DOTENV: dict = {}
for f in (ROOT / "infra" / ".env", ROOT / ".env"):
    if f.exists():
        _DOTENV.update({k: v for k, v in dotenv_values(f).items() if v})

# pid: (name, mock path on the hub, demo credentials {field: value}, timeout s)
SPEC: dict[str, tuple[str, str, dict, float]] = {
    "solcast": ("Solcast rooftop forecast", "/solcast", {"KEY": "mock-solcast-key"}, 10),
    "watttime": ("WattTime marginal emissions", "/watttime", {"USER": "ck-demo", "PASSWORD": "mock-watttime-pass"}, 8),
    "bhashini": ("Bhashini speech + translation", "/bhashini", {"KEY": "mock-bhashini-key"}, 20),
    "ewaybill": ("E-way bill (GSP)", "/ewaybill/v1.03", {"APPID": "mock-gsp-appid", "SECRET": "mock-gsp-secret", "USER": "vbw-ewb", "PASSWORD": "mock-ewb-pass"}, 15),
    "aa": ("Account Aggregator", "/aa/v2", {"KEY": "mock-aa-key"}, 10),
    "ocen": ("OCEN loan offers", "/ocen/v4", {"KEY": "mock-ocen-key"}, 12),
    "carbonmark": ("Carbonmark credit prices", "/carbonmark", {"KEY": "mock-carbonmark-key"}, 8),
    "imd": ("IMD warnings", "/imd/api", {}, 10),
    "cea": ("CEA installed capacity", "/cea/api/v1", {}, 10),
    "docai": ("Document AI", "/docai/v1", {"KEY": "mock-docai-key", "PROCESSOR": "projects/carbonkhata/locations/asia-south1/processors/mtc-parser"}, 25),
    "lims": ("Lab LIMS", "/lims/api/v1", {"KEY": "mock-lims-key"}, 8),
    "pxil": ("PXIL / HPX prices", "/pxil/api/v1", {"KEY": "mock-pxil-key"}, 8),
    "carboninterface": ("Carbon Interface", "/carboninterface/api/v1", {"KEY": "mock-carboninterface-key"}, 8),
    "ecostruxure": ("Schneider EcoStruxure", "/ecostruxure/api/v1", {"KEY": "mock-ecostruxure-key"}, 8),
    "opcua": ("OPC UA gateway", "/opcua/api", {"KEY": "mock-opcua-key"}, 4),
    "awsiot": ("AWS IoT Core", "/awsiot", {"KEY": "mock-awsiot-key"}, 4),
    "claude": ("Claude vision", "/anthropic/v1", {"KEY": "mock-claude-key", "MODEL": "claude-sonnet-5-5"}, 40),
    "ulip": ("ULIP (VAHAN)", "/ulip/v1.0.0", {"USER": "ck-demo", "PASSWORD": "mock-ulip-pass"}, 12),
    "mca": ("MCA company data", "/mca/v1", {"KEY": "mock-mca-key"}, 12),
    "gs1": ("GS1 DataKart", "/gs1/datakart/v1", {"KEY": "mock-gs1-key"}, 8),
}


def _env(name: str) -> str:
    return os.environ.get(name) or _DOTENV.get(name) or ""


def conf(pid: str, field: str) -> str:
    """URL or credential. Credentials fall back to the hub's demo values only while the URL is the hub's."""
    if field == "URL":
        return (_env(f"{pid.upper()}_URL") or settings.mock_hub_url.rstrip("/") + SPEC[pid][1]).rstrip("/")
    v = _env(f"{pid.upper()}_{field}")
    if v or _env(f"{pid.upper()}_URL"):
        return v
    return SPEC[pid][2].get(field, "")


def _hdr(pid: str) -> Callable[[], dict]:
    k = lambda: conf(pid, "KEY")
    return {
        "bhashini": lambda: {"Authorization": k()},
        "aa": lambda: {"client_api_key": k()},
        "claude": lambda: {"x-api-key": k(), "anthropic-version": "2023-06-01"},
        "mca": lambda: {"x-api-key": k()},
        "imd": dict, "cea": dict, "watttime": dict, "ewaybill": dict, "ulip": dict,
    }.get(pid, lambda: {"Authorization": f"Bearer {k()}"} if k() else {})


for _pid, (_name, _path, _creds, _to) in SPEC.items():
    PROVIDERS[_pid] = Provider(_pid, _name, (lambda p=_pid: conf(p, "URL")), _hdr(_pid), _to, retries=1 if _to > 15 else 2)

_tokens: dict[str, tuple[str, float]] = {}


def _src(pid: str) -> str:
    return "live" if PROVIDERS[pid].mode == "live" else "mock"


def _ok(r, pid: str, what: str = "") -> Any:
    if r.status_code >= 400:
        try:
            j = r.json()
        except ValueError:
            j = {}
        err = j.get("error") if isinstance(j, dict) else None
        msg = ((err.get("message") if isinstance(err, dict) else err) or j.get("message") or j.get("errorMsg")) if isinstance(j, dict) else None
        raise ProviderError(f"{what or pid}: HTTP {r.status_code}{' · ' + str(msg) if msg else ''}", r.status_code)
    return r.json()


def _token(pid: str, ttl: float, login: Callable[[], str]) -> str:
    t = _tokens.get(pid)
    if t and time.time() < t[1]:
        return t[0]
    tok = login()
    _tokens[pid] = (tok, time.time() + ttl)
    return tok


# ================================================================== energy and grid
def solcast_forecast(kwp: float = 250) -> dict:
    def fetch():
        j = _ok(PROVIDERS["solcast"].request("GET", "/rooftop_sites/vbw-roof-01/forecasts", params={"hours": 48, "format": "json"}), "solcast")
        f = j["forecasts"][:48]   # next 24 h in 30-min periods
        kwh = lambda k: round(sum(x[k] * 1000 * 0.5 for x in f), 1)
        return {"source": _src("solcast"), "p10Kwh": kwh("pv_estimate10"), "p50Kwh": kwh("pv_estimate"), "p90Kwh": kwh("pv_estimate90"), "periods": len(f),
                "series": [{"t": x["period_end"], "kw": round(x["pv_estimate"] * 1000, 1)} for x in f]}
    out = cached("solcast", 1800, fetch, lambda e: {"source": "unavailable", "error": str(e)})
    om = I.solar_forecast()
    out = {**out, "openMeteoKwh": round(I.pv_kwh(om["hours"][:24], kwp), 1) if om.get("hours") else None}
    return out


def watttime_signal() -> dict:
    def login() -> str:
        cred = base64.b64encode(f"{conf('watttime', 'USER')}:{conf('watttime', 'PASSWORD')}".encode()).decode()
        return _ok(PROVIDERS["watttime"].request("GET", "/login", headers={"Authorization": f"Basic {cred}"}), "watttime login")["token"]

    def fetch():
        h = {"Authorization": f"Bearer {_token('watttime', 1700, login)}"}
        now = _ok(PROVIDERS["watttime"].request("GET", "/v3/signal-index", params={"region": "IN_EAST", "signal_type": "co2_moer"}, headers=h), "watttime")
        fc = _ok(PROVIDERS["watttime"].request("GET", "/v3/forecast", params={"region": "IN_EAST", "signal_type": "co2_moer", "horizon_hours": 24}, headers=h), "watttime forecast")
        pts = fc["data"]
        hourly: dict[str, list] = {}
        for p in pts:
            hourly.setdefault(p["point_time"][:13], []).append(p["value"])
        hrs = sorted(((k, statistics.mean(v)) for k, v in hourly.items()), key=lambda x: x[1])
        to_ist = lambda k: (dt.datetime.fromisoformat(k + ":00:00+00:00") + dt.timedelta(hours=5, minutes=30)).strftime("%H:00")
        return {"source": _src("watttime"), "percentile": now["data"][0]["value"], "pointTime": now["data"][0]["point_time"], "model": now["meta"].get("model", {}).get("type"),
                "cleanestHours": [to_ist(k) for k, _ in hrs[:3]], "dirtiestHours": [to_ist(k) for k, _ in hrs[-3:]],
                "marginalKgPerKwhRange": [round(hrs[0][1] / 2204.62, 3), round(hrs[-1][1] / 2204.62, 3)]}
    return cached("watttime", 300, fetch, lambda e: {"source": "unavailable", "error": str(e)})


def pxil_compare(date: Optional[str] = None) -> dict:
    d = date or dt.date.today().isoformat()
    di = (dt.date.fromisoformat(d) - dt.date(1970, 1, 1)).days

    def fetch():
        iex = I.market_adapter().day(di)
        out = {"IEX": round(statistics.mean(b["dam"] for b in iex), 3)}
        vols = {}
        for ex in ("PXIL", "HPX"):
            j = _ok(PROVIDERS["pxil"].request("GET", f"/{ex}/DAM/prices", params={"date": d}), f"{ex}")
            out[ex] = round(statistics.mean(b["priceRsMWh"] for b in j["blocks"]) / 1000, 3)
            vols[ex] = round(statistics.mean(b["volumeMW"] for b in j["blocks"]), 1)
        best = min(out, key=out.get)
        return {"source": _src("pxil"), "date": d, "avgRsPerKwh": out, "avgVolumeMW": vols, "cheapest": best,
                "note": "Average day-ahead price; IEX also has far deeper volume, so the pool keeps IEX as primary."}
    return cached(f"pxil:{d}", 3600, fetch, lambda e: {"source": "unavailable", "error": str(e)})


def cea_capacity(state: str = "Jharkhand") -> dict:
    def fetch():
        j = _ok(PROVIDERS["cea"].request("GET", "/installed-capacity", params={"state": state}), "cea")
        tot = sum(x["capacity"] for x in j["data"]) or 1
        return {"source": _src("cea"), "state": j["state"], "asOn": j["asOn"], "totalMw": tot, "mix": [{**x, "sharePct": round(x["capacity"] / tot * 100, 1)} for x in j["data"] if x["capacity"]]}
    return cached(f"cea:{state}", 86400, fetch, lambda e: {"source": "unavailable", "error": str(e)})


def imd_warnings(district_id: str = "333") -> dict:
    def fetch():
        j = _ok(PROVIDERS["imd"].request("GET", "/warnings_district_api.php", params={"id": district_id}), "imd")[0]
        days = [{"day": k, "warning": j[f"Day_{k}"], "color": j[f"Day{k}_Color"]} for k in range(1, 6)]
        return {"source": _src("imd"), "district": j["District"], "date": j["Date"], "days": days,
                "active": [d for d in days if d["color"] in ("Yellow", "Orange", "Red")]}
    return cached(f"imd:{district_id}", 3600, fetch, lambda e: {"source": "unavailable", "error": str(e)})


# ================================================================== plant data
def ecostruxure_crosscheck() -> dict:
    j = _ok(PROVIDERS["ecostruxure"].request("GET", "/sources/Main_Incomer_PM8000/measurements"), "ecostruxure")
    m = {x["name"]: x for x in j["measurements"]}
    hes = I.smart_meter_latest("incomer") or {}
    a, b = (m.get("Active Energy Delivered (Into Load)") or {}).get("value"), hes.get("value")
    diff = round((a - b) / b * 100, 3) if a and b else None
    return {"source": _src("ecostruxure"), "device": j["device"], "kw": m["Active Power"]["value"], "quality": m["Active Power"]["quality"], "pf": m["Power Factor Total"]["value"],
            "frequencyHz": m["Frequency"]["value"], "registerKwh": a, "utilityRegisterKwh": b, "diffPct": diff,
            "verdict": None if diff is None else ("agrees with the utility meter" if abs(diff) <= 0.5 else "check CT ratio / meter: disagreement above 0.5 %")}


OPC_NODES = ["ns=2;s=PaintOven.BurnerOn", "ns=2;s=PaintOven.ZoneTemp", "ns=2;s=Compressor.Loaded", "ns=2;s=Compressor.Pressure", "ns=2;s=WeldBay.ActiveStations", "ns=2;s=Genset.Running"]


def opcua_states() -> dict:
    j = _ok(PROVIDERS["opcua"].request("POST", "/read", json={"nodesToRead": [{"nodeId": n, "attributeId": 13} for n in OPC_NODES], "maxAge": 0, "timestampsToReturn": "Both"}), "opcua")
    rows = []
    for n, r in zip(OPC_NODES, j["results"]):
        rows.append({"node": n, "name": n.split(";s=")[1], "value": (r.get("value") or {}).get("body"), "type": (r.get("value") or {}).get("type"),
                     "status": "Good" if r.get("statusCode") == 0 else r.get("statusText", "Bad"), "at": r.get("sourceTimestamp")})
    return {"source": _src("opcua"), "nodes": rows}


def gateway_shadow(thing: str = "vbw-gateway-01") -> dict:
    j = _ok(PROVIDERS["awsiot"].request("GET", f"/things/{thing}/shadow"), "awsiot")
    rep = j["state"]["reported"]
    return {"source": _src("awsiot"), "thing": thing, "reported": rep, "desired": j["state"].get("desired"), "version": j["version"],
            "inSync": all(rep.get(k) == v for k, v in (j["state"].get("desired") or {}).items() if k in rep), "ageS": int(time.time() - rep.get("lastSeen", time.time()))}


def claude_meter_read(data: bytes, mime: str) -> dict:
    body = {"model": conf("claude", "MODEL") or "claude-sonnet-5-5", "max_tokens": 300, "messages": [{"role": "user", "content": [
        {"type": "image", "source": {"type": "base64", "media_type": mime or "image/jpeg", "data": base64.b64encode(data).decode()}},
        {"type": "text", "text": "Read the cumulative kWh import register on this electricity meter. Reply with JSON only: meter_type, register, reading, unit, legible, confidence."}]}]}
    j = _ok(PROVIDERS["claude"].request("POST", "/messages", json=body), "claude")
    import json
    txt = "".join(c.get("text", "") for c in j["content"] if c.get("type") == "text")
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        raise ProviderError("claude: no JSON in the reply")
    out = json.loads(m.group(0))
    return {"source": _src("claude"), **out, "tokens": j.get("usage")}


# ================================================================== capture and language
def bhashini_transcribe(audio: bytes, fmt: str = "ogg") -> dict:
    body = {"pipelineTasks": [{"taskType": "asr", "config": {"language": {"sourceLanguage": "hi"}, "serviceId": "ai4bharat/conformer-hi-gpu--t4", "audioFormat": fmt, "samplingRate": 16000}},
                              {"taskType": "translation", "config": {"language": {"sourceLanguage": "hi", "targetLanguage": "en"}, "serviceId": "ai4bharat/indictrans-v2-all-gpu--t4"}}],
            "inputData": {"audio": [{"audioContent": base64.b64encode(audio).decode()}]}}
    j = _ok(PROVIDERS["bhashini"].request("POST", "/services/inference/pipeline", json=body), "bhashini")
    asr = next((t for t in j["pipelineResponse"] if t["taskType"] == "asr"), {})
    tr = next((t for t in j["pipelineResponse"] if t["taskType"] == "translation"), {})
    return {"source": _src("bhashini"), "hindi": (asr.get("output") or [{}])[0].get("source", ""), "english": (tr.get("output") or [{}])[0].get("target", "")}


REG_WORDS = {"diesel": "DIESEL", "lpg": "LPG", "paint": "PAINT", "thinner": "THINNER", "co2": "CO2_GAS", "steel": "HR_SHEET", "oil": "HYD_OIL"}


def parse_spoken(english: str) -> Optional[dict]:
    """'diesel 40 litre slip CH-2291' → {registerId: DIESEL, qty: 40, docRef: CH-2291}."""
    t = english.lower()
    reg = next((v for k, v in REG_WORDS.items() if re.search(rf"\b{k}\b", t)), None)
    q = re.search(r"\b(\d+(?:\.\d+)?)\b", t)
    slip = re.search(r"slip\s+([a-z]{1,4}-?\d{2,6})", t)
    if not (reg and q):
        return None
    return {"registerId": reg, "qty": float(q.group(1)), "docRef": slip.group(1).upper() if slip else None}


def docai_parse(data: bytes, mime: str) -> dict:
    j = _ok(PROVIDERS["docai"].request("POST", f"/{conf('docai', 'PROCESSOR')}:process", json={"rawDocument": {"content": base64.b64encode(data).decode(), "mimeType": mime or "application/pdf"},
                                                                                              "skipHumanReview": True}), "docai")
    ents = {e["type"]: {"value": e["mentionText"], "confidence": e.get("confidence")} for e in j["document"]["entities"]}
    low = [k for k, v in ents.items() if (v["confidence"] or 0) < 0.9]
    return {"source": _src("docai"), "fields": ents, "needsReview": low}


# ================================================================== identity, tax, logistics
def _ewb_token() -> str:
    def login() -> str:
        h = {"gspappid": conf("ewaybill", "APPID"), "gspappsecret": conf("ewaybill", "SECRET")}
        j = _ok(PROVIDERS["ewaybill"].request("POST", "/auth", headers=h, json={"action": "ACCESSTOKEN", "username": conf("ewaybill", "USER"), "password": conf("ewaybill", "PASSWORD")}),
                "e-way bill auth")
        return j["authtoken"]
    return _token("ewaybill", 6 * 3600 - 300, login)   # NIC tokens last 6 hours


def ewaybills_for(day: dt.date, gstin: str) -> dict:
    r = PROVIDERS["ewaybill"].request("GET", "/ewayapi/GetEwayBillsofOtherParty", params={"date": day.strftime("%d/%m/%Y")}, headers={"authtoken": _ewb_token(), "gstin": gstin})
    if r.status_code == 401:
        _tokens.pop("ewaybill", None)
    j = _ok(r, "e-way bill")
    return {"source": _src("ewaybill"), "date": day.isoformat(), "bills": j.get("data") or []}


def freight_estimate(vehicle: str, weight_t: float, km: float) -> dict:
    def login() -> str:
        return _ok(PROVIDERS["ulip"].request("POST", "/user/login", json={"username": conf("ulip", "USER"), "password": conf("ulip", "PASSWORD")}), "ulip login")["response"]["id"]
    v = _ok(PROVIDERS["ulip"].request("POST", "/VAHAN/01", json={"vehiclenumber": vehicle}, headers={"Authorization": f"Bearer {_token('ulip', 3000, login)}"}), "ulip")
    rc = v["response"][0]["response"]
    est = _ok(PROVIDERS["carboninterface"].request("POST", "/estimates", json={"type": "shipping", "weight_value": weight_t, "weight_unit": "t", "distance_value": km,
                                                                               "distance_unit": "km", "transport_method": "truck"}), "carbon interface")["data"]["attributes"]
    return {"source": _src("carboninterface"), "vehicle": {"number": rc["rc_regn_no"], "class": rc["rc_vh_class_desc"], "fuel": rc["rc_fuel_desc"], "norms": rc["rc_norms_desc"],
                                                           "gvwKg": int(rc["rc_gvw"]), "source": _src("ulip")},
            "weightT": weight_t, "km": km, "kgCo2e": est["carbon_kg"], "kgPerTkm": round(est["carbon_kg"] / max(weight_t * km, 1e-9), 4)}


def mca_company(cin: str) -> dict:
    j = _ok(PROVIDERS["mca"].request("POST", "/company/master-data", json={"cin": cin}), "mca")
    return {"source": _src("mca"), **{k: j.get(k) for k in ("cin", "company_name", "company_status", "class_of_company", "date_of_incorporation", "paid_up_capital", "roc", "registered_address")},
            "directors": j.get("directors", [])}


# ================================================================== finance and markets
def green_loan(requested: float, saving_pct: Optional[float]) -> dict:
    aa = PROVIDERS["aa"]
    c = _ok(aa.request("POST", "/Consent", json={"ver": "2.0.0", "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(), "txnid": f"ck-{int(time.time())}",
                                                 "ConsentDetail": {"consentStart": dt.date.today().isoformat(), "consentMode": "STORE", "fetchType": "ONETIME", "consentTypes": ["SUMMARY", "TRANSACTIONS"],
                                                                   "fiTypes": ["DEPOSIT"], "DataConsumer": {"id": "carbonkhata-fiu"}, "Customer": {"id": "9800000003@demo-aa"},
                                                                   "Purpose": {"code": "105", "text": "Green capex loan underwriting"},
                                                                   "FIDataRange": {"from": (dt.date.today() - dt.timedelta(days=365)).isoformat(), "to": dt.date.today().isoformat()},
                                                                   "DataLife": {"unit": "MONTH", "value": 1}, "Frequency": {"unit": "MONTH", "value": 1}}}), "aa consent")
    hnd = c["ConsentHandle"]
    status = {}
    for _ in range(12):   # the owner approves in the AA app; poll the handle
        status = _ok(aa.request("GET", f"/Consent/handle/{hnd}"), "aa status")["ConsentStatus"]
        if status["status"] == "READY":
            break
        time.sleep(0.6)
    if status.get("status") != "READY":
        return {"source": _src("aa"), "consent": "PENDING", "consentHandle": hnd, "note": "Waiting for the owner to approve the consent in the AA app."}
    s = _ok(aa.request("POST", "/FI/request", json={"Consent": {"id": status["id"]}, "FIDataRange": {}}), "aa fi request")
    fi = _ok(aa.request("GET", f"/FI/fetch/{s['sessionId']}"), "aa fetch")
    months = fi.get("x-decryptedSummary", {}).get("months", [])
    avg_bal = statistics.mean(m["avgBalance"] for m in months) if months else None
    inflow = statistics.mean(m["credits"] for m in months) if months else None
    bounces = sum(m["bounces"] for m in months)
    score = max(0.0, min(1.0, (saving_pct or 0) / 25))
    offers = _ok(PROVIDERS["ocen"].request("POST", "/loanApplications", json={"requestedAmount": requested, "purpose": "Battery + solar expansion", "greenScore": round(score, 2),
                                                                              "evidence": {"avgMonthlyInflow": inflow, "avgBalance": avg_bal, "chequeBounces12m": bounces, "verifiedSavingPct": saving_pct}}),
                 "ocen")
    return {"source": _src("aa"), "consent": "READY", "bank": {"months": len(months), "avgMonthlyInflow": round(inflow or 0), "avgBalance": round(avg_bal or 0), "bounces12m": bounces},
            "greenScore": round(score, 2), "verifiedSavingPct": saving_pct, "applicationId": offers["loanApplicationId"], "offers": offers["offers"], "offersSource": _src("ocen")}


def credit_prices() -> dict:
    def fetch():
        rows = _ok(PROVIDERS["carbonmark"].request("GET", "/carbonProjects", params={"country": "India"}), "carbonmark")
        fx = I.fx_inr_per_eur()
        by: dict[str, list] = {}
        for r in rows:
            by.setdefault(r["category"], []).append(r["price"])
        usd_inr = round(fx["inrPerEur"] / 1.08, 2) if fx.get("inrPerEur") else None   # EUR/USD ≈ 1.08 (shown, not hidden)
        return {"source": _src("carbonmark"), "listings": len(rows), "medianUsdPerT": {k: round(statistics.median(v), 2) for k, v in by.items()},
                "inrPerUsd": usd_inr, "fxNote": "INR via the ECB EUR rate and EUR/USD 1.08" if usd_inr else "FX unavailable"}
    return cached("carbonmark", 3600, fetch, lambda e: {"source": "unavailable", "error": str(e)})


# ================================================================== FMCG
def lims_results(lot: str) -> dict:
    j = _ok(PROVIDERS["lims"].request("GET", "/samples", params={"lot": lot}), "lims")
    s = j[0]
    return {"source": _src("lims"), "lot": lot, "sampleId": s["sampleId"], "tests": s["tests"], "pass": all(t["status"] == "PASS" for t in s["tests"])}


def gs1_product(gtin: str) -> dict:
    return {"source": _src("gs1"), **_ok(PROVIDERS["gs1"].request("GET", f"/products/{gtin}"), "gs1")}


def gtin_body_check(body: str) -> str:
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(body)))
    return str((10 - s % 10) % 10)


SKU_GTIN = {sku: b + gtin_body_check(b) for sku, b in {"MC50": "890100000101", "GB100": "890100000102", "OD200": "890100000103"}.items()}


# ================================================================== status, probes
I.META.extend([
    ("ewaybill", "E-way bills", "NIC e-way bill API through a GSP", "Steel receipts posted from suppliers' e-way bills: no typing"),
    ("bhashini", "Hindi voice notes", "Bhashini (ASR + translation)", "WhatsApp voice note → register entry"),
    ("aa", "Bank data with consent", "Account Aggregator (ReBIT APIs)", "12 months of bank summary for green-loan underwriting"),
    ("ocen", "Loan offers", "OCEN 4.0 lenders", "Green capex loan offers on verified savings"),
    ("solcast", "Probabilistic solar forecast", "Solcast", "P10 / P50 / P90 roof output, compared with Open-Meteo"),
    ("watttime", "Marginal emissions", "WattTime v3 (India proxy)", "Cleanest and dirtiest hours to run flexible loads"),
    ("imd", "Weather warnings", "IMD district warnings", "Heat-wave / storm alerts for the plant's district"),
    ("cea", "State grid mix", "CEA data (installed capacity)", "Installed capacity by source for the state"),
    ("pxil", "Second exchanges", "PXIL / HPX member feed", "Day-ahead price comparison with IEX"),
    ("carbonmark", "Credit market prices", "Carbonmark", "Median prices of comparable Indian credits"),
    ("docai", "Certificate reader", "Google Document AI", "Mill test certificate fields (heat no., grade, weight)"),
    ("claude", "Meter photo reader", "Claude vision (Messages API)", "kWh register from a meter photo, for plants without smart meters"),
    ("ecostruxure", "Schneider meters", "EcoStruxure PME (partner API)", "Second meter on the incomer, cross-checked with the utility"),
    ("opcua", "Machine states", "OPC UA (via REST gateway)", "Oven burner, compressor load, welding stations, genset"),
    ("awsiot", "Gateway fleet", "AWS IoT Core device shadow", "Gateway firmware, uplink and queue depth"),
    ("ulip", "Vehicle data", "ULIP (VAHAN)", "Truck class, fuel and emission norm for dispatch carbon"),
    ("carboninterface", "Freight carbon", "Carbon Interface", "kg CO₂ per trip from weight × distance"),
    ("mca", "Company check", "MCA data via a provider", "Company status and directors at onboarding"),
    ("lims", "Lab results", "LIMS (per lab)", "Lot test results into the batch record"),
    ("gs1", "Product master", "GS1 India DataKart", "GTIN lookup and GS1 Digital Link for pack QR"),
])
for _pid in SPEC:
    if SPEC[_pid][2]:
        I.NEEDS_KEY[_pid] = (lambda p=_pid: all(conf(p, f) for f in SPEC[p][2]))

I.PROBES.update({
    "solcast": lambda: (_cache.pop("solcast", None), solcast_forecast())[1],
    "watttime": lambda: (_cache.pop("watttime", None), watttime_signal())[1],
    "bhashini": lambda: bhashini_transcribe(b"OggS-probe"),
    "ewaybill": lambda: {"bills": len(ewaybills_for(dt.date.today(), "20AAACV1234F1Z3")["bills"])},
    "aa": lambda: {"consent": _ok(PROVIDERS["aa"].request("POST", "/Consent", json={"ConsentDetail": {"Customer": {"id": "9800000003@demo-aa"}}}), "aa")["ConsentHandle"]},
    "ocen": lambda: _ok(PROVIDERS["ocen"].request("POST", "/loanApplications", json={"requestedAmount": 1_000_000, "greenScore": 0.5}), "ocen")["status"],
    "carbonmark": lambda: (_cache.pop("carbonmark", None), credit_prices())[1],
    "imd": lambda: (_cache.pop("imd:333", None), imd_warnings())[1],
    "cea": lambda: (_cache.pop("cea:Jharkhand", None), cea_capacity())[1],
    "pxil": lambda: (_cache.pop(f"pxil:{dt.date.today().isoformat()}", None), pxil_compare())[1],
    "docai": lambda: docai_parse(b"%PDF-1.4 probe", "application/pdf"),
    "claude": lambda: claude_meter_read(b"\xff\xd8probe", "image/jpeg"),
    "ecostruxure": lambda: ecostruxure_crosscheck(),
    "opcua": lambda: opcua_states(),
    "awsiot": lambda: gateway_shadow(),
    "ulip": lambda: freight_estimate("JH05AX1234", 4, 80)["vehicle"],
    "carboninterface": lambda: freight_estimate("JH05AX1234", 4, 80),
    "mca": lambda: mca_company("U28999JH2009PTC012345"),
    "lims": lambda: lims_results("WF-2604"),
    "gs1": lambda: gs1_product(SKU_GTIN["MC50"]),
})
