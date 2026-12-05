"""The other 20 providers: Tier-2 and Tier-3 APIs from docs/api-integrations.md.

Each keeps the real service's path layout, auth and JSON shape where one is published. Where none is published
(IEX-style member feeds, partner APIs, per-lab LIMS), the shape is a documented assumption, marked "assumed" in the
profile. Values are deterministic per day/key where the real data would be, and follow the simulator where the real
system would see the plant (meters, machine states, device shadows).
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import os
import re
import secrets
import time
import uuid
from typing import Optional

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from . import models as M
from .profiles import KEYS, TOKENS

IST = M.IST
SIM_URL = os.environ.get("SIM_CONTROL_URL") or "http://127.0.0.1:5175"
r = APIRouter()
TRANSCRIPTS: dict[str, str] = {}   # sha256 of an audio file -> what was said (set by the WhatsApp simulator)


def _h(*parts) -> float:
    return M.h01(*parts)


def _now() -> dt.datetime:
    return dt.datetime.now(IST)


def _z(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


async def _sim_devices() -> dict[str, dict]:
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            res = await c.get(f"{SIM_URL}/sim/devices")
            return {d["id"]: d for d in res.json()} if res.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        return {}


def _issue(pid: str) -> str:
    t = secrets.token_urlsafe(24)
    TOKENS.setdefault(pid, set()).add(t)
    return t


def register(app, gate, done, sim_incomer, err_fmt: dict):
    """Attach the routes. gate/done are the hub's shared auth → chaos → latency pipeline."""
    err_fmt.update({
        "claude": lambda st, m: {"type": "error", "error": {"type": {401: "authentication_error", 429: "rate_limit_error", 400: "invalid_request_error"}.get(st, "api_error" if st < 529 else "overloaded_error"), "message": m}},
        "docai": lambda st, m: {"error": {"code": st, "message": m, "status": {401: "UNAUTHENTICATED", 429: "RESOURCE_EXHAUSTED", 400: "INVALID_ARGUMENT"}.get(st, "UNAVAILABLE")}},
        "awsiot": lambda st, m: {"message": m, "traceId": str(uuid.uuid4())},
        "bhashini": lambda st, m: {"detail": {"kind": "Error", "message": m}},
        "watttime": lambda st, m: {"error": m},
        "carboninterface": lambda st, m: {"message": m},
        "ewaybill": lambda st, m: {"status": "0", "error": {"errorCodes": {401: "106", 429: "130"}.get(st, "500"), "message": m}},
        "ulip": lambda st, m: {"response": [], "error": "true", "code": str(st), "message": m},
        "aa": lambda st, m: {"ver": "2.0.0", "timestamp": _z(_now()), "txnid": str(uuid.uuid4()), "errorCode": {401: "Unauthorized", 429: "TooManyRequests"}.get(st, "InternalError"), "errorMsg": m},
    })

    # ------------------------------------------------------------------ Solcast
    @r.get("/solcast/rooftop_sites/{site_id}/forecasts", tags=["Solcast"])
    async def solcast(site_id: str, req: Request, hours: int = 48, format: str = "json"):
        if (x := await gate("solcast", req)):
            return x
        kwp = 250.0
        t0 = _now().replace(minute=0, second=0, microsecond=0) + dt.timedelta(minutes=30)
        out = []
        for i in range(hours * 2):
            t = t0 + dt.timedelta(minutes=30 * i)
            sun = M.sun_at(t.hour + t.minute / 60)
            cloud = M.cloud_at(t.date(), t.hour, 22.8, 86.18)
            p50 = kwp * 0.82 * sun * (1 - 0.7 * cloud / 100)
            out.append({"pv_estimate": round(p50 / 1000, 4), "pv_estimate10": round(p50 * 0.72 / 1000, 4), "pv_estimate90": round(min(kwp * 0.85 * sun, p50 * 1.2) / 1000, 4),
                        "period_end": _z(t).replace("Z", ".0000000Z"), "period": "PT30M"})
        return done("solcast", req, {"forecasts": out})

    # ------------------------------------------------------------------ WattTime v3
    @r.get("/watttime/login", tags=["WattTime"])
    async def wt_login(req: Request):
        a = req.headers.get("authorization", "")
        user, _, pw = base64.b64decode(a[6:]).decode().partition(":") if a.startswith("Basic ") else ("", "", "")
        if (user, pw) != KEYS["watttime"]:
            return JSONResponse({"error": "Unauthorized"}, status_code=401)
        return {"token": _issue("watttime")}

    @r.get("/watttime/v3/signal-index", tags=["WattTime"])
    async def wt_index(req: Request, region: str = "IN_EAST", signal_type: str = "co2_moer"):
        if (x := await gate("watttime", req)):
            return x
        t = _now().replace(second=0, microsecond=0)
        t -= dt.timedelta(minutes=t.minute % 5)
        h = t.hour + t.minute / 60
        # evening peak (coal + gas peakers on the margin) is dirtiest; midday solar the cleanest
        v = 50 + 35 * (1 if 18 <= h < 23 else -0.6 * M.sun_at(h)) + 10 * (_h("wt", t.isoformat()) - 0.5)
        return done("watttime", req, {"data": [{"point_time": _z(t).replace("Z", "+00:00"), "value": round(max(0, min(100, v)))}],
                                      "meta": {"region": region, "signal_type": signal_type, "units": "percentile", "data_point_period_seconds": 300, "model": {"type": "proxy", "date": "2024-10-01"},
                                               "generated_at": _z(_now()).replace("Z", "+00:00"), "warnings": [{"type": "PROXY_MODEL", "message": "India: modelled proxy signal"}]}})

    @r.get("/watttime/v3/forecast", tags=["WattTime"])
    async def wt_forecast(req: Request, region: str = "IN_EAST", signal_type: str = "co2_moer", horizon_hours: int = 24):
        if (x := await gate("watttime", req)):
            return x
        t0 = _now().replace(minute=0, second=0, microsecond=0)
        data = []
        for i in range(min(horizon_hours, 72) * 12):
            t = t0 + dt.timedelta(minutes=5 * i)
            h = t.hour + t.minute / 60
            kg = 0.82 + (0.18 if 18 <= h < 23 else -0.16 * M.sun_at(h)) + 0.02 * (_h("wtf", t.isoformat()) - 0.5)
            data.append({"point_time": _z(t).replace("Z", "+00:00"), "value": round(kg * 2204.62, 1)})   # lbs CO2 / MWh, as WattTime reports MOER
        return done("watttime", req, {"data": data, "meta": {"region": region, "signal_type": signal_type, "units": "lbs_co2_per_mwh", "data_point_period_seconds": 300,
                                                             "generated_at": _z(t0).replace("Z", "+00:00")}})

    # ------------------------------------------------------------------ Bhashini (Dhruva inference pipeline)
    @r.post("/bhashini/services/inference/pipeline", tags=["Bhashini"])
    async def bhashini(req: Request):
        if (x := await gate("bhashini", req)):
            return x
        b = await req.json()
        tasks = b.get("pipelineTasks", [])
        audio = ((b.get("inputData") or {}).get("audio") or [{}])[0].get("audioContent", "")
        if not audio:
            return done("bhashini", req, {"detail": {"kind": "Error", "message": "inputData.audio[0].audioContent is required"}}, 400)
        raw = base64.b64decode(audio)
        sha = hashlib.sha256(raw).hexdigest()
        said = TRANSCRIPTS.get(sha)
        if not said:   # an audio file we did not see being recorded: a plausible shop-floor note
            said = ["डीज़ल चालीस लीटर स्लिप सी एच दो दो नौ एक", "एलपीजी उन्नीस किलो", "पेंट बाईस लीटर"][int(_h("bh", sha) * 3)]
        en = _hi_to_en(said)
        resp = []
        for t in tasks:
            if t.get("taskType") == "asr":
                resp.append({"taskType": "asr", "config": {"serviceId": "ai4bharat/conformer-hi-gpu--t4", "language": {"sourceLanguage": "hi"}}, "output": [{"source": said}], "audio": None})
            elif t.get("taskType") == "translation":
                resp.append({"taskType": "translation", "config": {"serviceId": "ai4bharat/indictrans-v2-all-gpu--t4", "language": {"sourceLanguage": "hi", "targetLanguage": "en"}},
                             "output": [{"source": said, "target": en}]})
        return done("bhashini", req, {"pipelineResponse": resp})

    # ------------------------------------------------------------------ E-way bill (NIC API through a GSP)
    @r.post("/ewaybill/v1.03/auth", tags=["E-way bill (GSP)"])
    async def ewb_auth(req: Request):
        h = req.headers
        if (h.get("gspappid", ""), h.get("gspappsecret", "")) != KEYS["ewaybill"]:
            return JSONResponse({"status": "0", "error": {"errorCodes": "108", "message": "Invalid GSP credentials"}}, status_code=401)
        b = await req.json() if req.headers.get("content-type", "").startswith("application/json") else {}
        if b.get("action") != "ACCESSTOKEN" or not b.get("username"):
            return JSONResponse({"status": "0", "error": {"errorCodes": "106", "message": "Invalid user name or password"}}, status_code=400)
        exp = _now() + dt.timedelta(hours=6)
        return {"status": "1", "authtoken": _issue("ewaybill"), "sek": base64.b64encode(secrets.token_bytes(32)).decode(), "tokenExpiry": exp.strftime("%d/%m/%Y %I:%M:%S %p")}

    @r.get("/ewaybill/v1.03/ewayapi/GetEwayBillsofOtherParty", tags=["E-way bill (GSP)"])
    async def ewb_other(req: Request, date: str):
        if (x := await gate("ewaybill", req)):
            return x
        try:
            d = dt.datetime.strptime(date, "%d/%m/%Y").date()
        except ValueError:
            return done("ewaybill", req, {"status": "0", "error": {"errorCodes": "315", "message": "Invalid date format, use dd/mm/yyyy"}}, 400)
        gstin = req.headers.get("gstin", "20AAACV1234F1Z3")
        return done("ewaybill", req, {"status": "1", "data": _ewbs(d, gstin)})

    @r.get("/ewaybill/v1.03/ewayapi/GetEwayBill", tags=["E-way bill (GSP)"])
    async def ewb_one(req: Request, ewbNo: str):
        if (x := await gate("ewaybill", req)):
            return x
        for back in range(0, 15):
            for e in _ewbs(_now().date() - dt.timedelta(days=back), req.headers.get("gstin", "20AAACV1234F1Z3")):
                if str(e["ewbNo"]) == ewbNo:
                    return done("ewaybill", req, {"status": "1", "data": e})
        return done("ewaybill", req, {"status": "0", "error": {"errorCodes": "325", "message": "Could not retrieve data"}}, 404)

    # ------------------------------------------------------------------ Account Aggregator (ReBIT FIU-facing)
    CONSENTS: dict[str, dict] = {}
    SESSIONS: dict[str, str] = {}

    def _aa(body: dict) -> dict:
        return {"ver": "2.0.0", "timestamp": _z(_now()), "txnid": str(uuid.uuid4()), **body}

    @r.post("/aa/v2/Consent", tags=["Account Aggregator"])
    async def aa_consent(req: Request):
        if (x := await gate("aa", req)):
            return x
        b = await req.json()
        cust = ((b.get("ConsentDetail") or {}).get("Customer") or {}).get("id", "")
        if not cust.endswith("@demo-aa"):
            return done("aa", req, _aa({"errorCode": "InvalidRequest", "errorMsg": "Customer.id must be a VUA on this AA (e.g. 9800000003@demo-aa)"}), 400)
        hnd = str(uuid.uuid4())
        CONSENTS[hnd] = {"status": "PENDING", "at": time.time(), "id": None, "cust": cust}
        return done("aa", req, _aa({"Customer": {"id": cust}, "ConsentHandle": hnd}))

    @r.get("/aa/v2/Consent/handle/{handle}", tags=["Account Aggregator"])
    async def aa_status(handle: str, req: Request):
        if (x := await gate("aa", req)):
            return x
        c = CONSENTS.get(handle)
        if not c:
            return done("aa", req, _aa({"errorCode": "InvalidConsentHandle", "errorMsg": "Unknown consent handle"}), 404)
        if c["status"] == "PENDING" and time.time() - c["at"] > (0 if os.environ.get("MOCK_FAST") == "1" else 4):   # the owner approves in the AA app
            c.update(status="READY", id=str(uuid.uuid4()))
        return done("aa", req, _aa({"ConsentHandle": handle, "ConsentStatus": {"id": c["id"], "status": c["status"]}}))

    @r.post("/aa/v2/FI/request", tags=["Account Aggregator"])
    async def aa_fi_request(req: Request):
        if (x := await gate("aa", req)):
            return x
        b = await req.json()
        cid = (b.get("Consent") or {}).get("id")
        if not any(c["id"] == cid and c["status"] == "READY" for c in CONSENTS.values()):
            return done("aa", req, _aa({"errorCode": "InvalidConsentId", "errorMsg": "Consent is not active"}), 400)
        sid = str(uuid.uuid4())
        SESSIONS[sid] = cid
        return done("aa", req, _aa({"consentId": cid, "sessionId": sid}))

    @r.get("/aa/v2/FI/fetch/{session_id}", tags=["Account Aggregator"])
    async def aa_fetch(session_id: str, req: Request):
        if (x := await gate("aa", req)):
            return x
        if session_id not in SESSIONS:
            return done("aa", req, _aa({"errorCode": "InvalidSessionId", "errorMsg": "Unknown session"}), 404)
        months = []
        d = _now().date().replace(day=1)
        for i in range(12, 0, -1):
            m = (d - dt.timedelta(days=30 * i)).strftime("%Y-%m")
            inflow = 1.62e7 * (0.9 + 0.2 * _h("aa-in", m))
            months.append({"month": m, "credits": round(inflow), "debits": round(inflow * (0.93 + 0.05 * _h("aa-out", m))), "avgBalance": round(2.1e6 * (0.8 + 0.4 * _h("aa-bal", m))),
                           "bounces": 0 if _h("aa-b", m) > 0.08 else 1})
        enc = base64.b64encode(secrets.token_bytes(96)).decode()
        return done("aa", req, _aa({"FI": [{"fipID": "DEMO-BANK-FIP", "data": [{"linkRefNumber": "LRN-0001", "maskedAccNumber": "XXXXXX4521", "encryptedFI": enc,
                                                                                  "KeyMaterial": {"cryptoAlg": "ECDH", "curve": "Curve25519", "params": "cipher=AES/GCM/NoPadding;KeyPairGenerator=ECDH"}}]}],
                                         "x-decryptedSummary": {"accountType": "CURRENT", "bank": "Demo Bank (FIP)", "months": months}}))

    # ------------------------------------------------------------------ OCEN 4.0 (simplified lender API)
    @r.post("/ocen/v4/loanApplications", tags=["OCEN"])
    async def ocen_apply(req: Request):
        if (x := await gate("ocen", req)):
            return x
        b = await req.json()
        amt = float(b.get("requestedAmount", 2_500_000))
        score = float(b.get("greenScore", 0.6))
        offers = []
        for i, (lender, base) in enumerate((("Demo Cooperative Bank", 10.4), ("Demo NBFC Green Finance", 11.2), ("Demo SIDBI-refinanced lender", 9.6))):
            rate = round(base - 1.2 * score + 0.3 * _h("ocen", lender, amt), 2)
            n = 36 + 12 * i
            mr = rate / 1200
            emi = amt * mr * (1 + mr) ** n / ((1 + mr) ** n - 1)
            offers.append({"offerId": f"OFF-{uuid.uuid4().hex[:8].upper()}", "lender": lender, "principal": amt, "interestRate": rate, "tenureMonths": n, "emi": round(emi),
                           "processingFeePct": round(0.5 + 0.5 * _h("fee", lender), 2), "validTill": _z(_now() + dt.timedelta(days=7))})
        return done("ocen", req, {"loanApplicationId": f"LA-{uuid.uuid4().hex[:10]}", "status": "OFFERED", "productType": "TERM_LOAN_GREEN_CAPEX", "offers": offers}, 201)

    # ------------------------------------------------------------------ Carbonmark
    @r.get("/carbonmark/carbonProjects", tags=["Carbonmark"])
    async def cm_projects(req: Request, country: str = "India", category: Optional[str] = None):
        if (x := await gate("carbonmark", req)):
            return x
        cats = ["Renewable Energy", "Energy Efficiency", "Industrial Processing"]
        rows = []
        for i in range(9):
            cat = cats[i % 3]
            if category and category != cat:
                continue
            vint = 2019 + i % 5
            rows.append({"key": f"VCS-{1400 + 37 * i}", "name": f"Demo {cat.lower()} project {i + 1}", "country": country, "category": cat,
                         "methodologies": [{"id": ["ACM0002", "AMS-II.D", "AMS-III.Q"][i % 3]}], "vintage": str(vint), "registry": "VCS" if i % 2 == 0 else "GS",
                         "price": round((1.9 if cat == "Renewable Energy" else 3.6 if cat == "Energy Efficiency" else 5.1) * (0.85 + 0.3 * _h("cm", i, _now().date().isoformat())), 2),
                         "supply": round(2000 + 40000 * _h("cms", i))})
        return done("carbonmark", req, rows)

    # ------------------------------------------------------------------ IMD district warnings
    @r.get("/imd/api/warnings_district_api.php", tags=["IMD"])
    async def imd(req: Request, id: str = "333"):
        if (x := await gate("imd", req)):
            return x
        d = _now().date()
        row = {"Obj_id": id, "Date": d.isoformat(), "UTC": "0530", "District": "East Singhbhum" if id == "333" else f"District {id}"}
        labels = {0: ("No Warning", "Green"), 1: ("Heat Wave", "Yellow"), 2: ("Heat Wave", "Orange"), 3: ("Thunderstorm & Lightning", "Yellow")}
        for k in range(1, 6):
            day = d + dt.timedelta(days=k - 1)
            hot = day.month in (4, 5, 6)
            code = (2 if _h("imd", day.isoformat()) > 0.55 else 1) if hot else (3 if day.month in (7, 8, 9) and _h("imdr", day.isoformat()) > 0.6 else 0)
            row[f"Day_{k}"], row[f"Day{k}_Color"] = labels[code]
        return done("imd", req, [row])

    # ------------------------------------------------------------------ CEA installed capacity (assumed shape)
    @r.get("/cea/api/v1/installed-capacity", tags=["CEA"])
    async def cea(req: Request, state: str = "Jharkhand"):
        if (x := await gate("cea", req)):
            return x
        mix = {"Jharkhand": [("Coal", 4140), ("Hydro", 210), ("Solar", 410), ("Wind", 0), ("Biomass", 4), ("Gas", 0)],
               "All India": [("Coal", 218000), ("Lignite", 6620), ("Gas", 24540), ("Hydro", 47730), ("Nuclear", 8180), ("Solar", 105650), ("Wind", 48160), ("Biomass", 10750)]}
        rows = mix.get(state, mix["All India"])
        return done("cea", req, {"state": state, "asOn": (_now().date().replace(day=1) - dt.timedelta(days=1)).isoformat(), "unit": "MW",
                                 "data": [{"source": s, "capacity": c} for s, c in rows], "note": "Illustrative figures in the CEA format (mock)"})

    # ------------------------------------------------------------------ Google Document AI (form parser)
    @r.post("/docai/v1/projects/{project}/locations/{loc}/processors/{proc}:process", tags=["Document AI"])
    async def docai(project: str, loc: str, proc: str, req: Request):
        if (x := await gate("docai", req)):
            return x
        b = await req.json()
        raw = base64.b64decode((b.get("rawDocument") or {}).get("content", "") or b"")
        if not raw:
            return done("docai", req, {"error": {"code": 400, "message": "rawDocument.content is empty", "status": "INVALID_ARGUMENT"}}, 400)
        sha = hashlib.sha256(raw).hexdigest()
        heat = f"H{int(_h('heat', sha) * 900000) + 100000}"
        wt = round(3.0 + 3.5 * _h("wt", sha), 3)
        c, mn = round(0.12 + 0.08 * _h("c", sha), 3), round(0.45 + 0.4 * _h("mn", sha), 2)
        ents = [("supplier_name", "Sunrise Steel Traders (demo)"), ("certificate_number", f"MTC/{_now().year}/{int(_h('mtc', sha) * 90000) + 10000}"), ("heat_number", heat),
                ("grade", "IS 2062 E250"), ("thickness_mm", "3.15"), ("net_weight_t", f"{wt}"), ("carbon_pct", f"{c}"), ("manganese_pct", f"{mn}"), ("route", "BF-BOF")]
        text = "\n".join(f"{k.replace('_', ' ').title()}: {v}" for k, v in ents)
        return done("docai", req, {"document": {"mimeType": (b.get("rawDocument") or {}).get("mimeType", "application/pdf"), "text": text,
                                                "entities": [{"type": k, "mentionText": v, "confidence": round(0.86 + 0.13 * _h("conf", k, sha), 3), "id": str(i)} for i, (k, v) in enumerate(ents)],
                                                "pages": [{"pageNumber": 1, "dimension": {"width": 1654, "height": 2339, "unit": "pixels"}}]}})

    # ------------------------------------------------------------------ LIMS (assumed REST)
    @r.get("/lims/api/v1/samples", tags=["LIMS"])
    async def lims(req: Request, lot: str):
        if (x := await gate("lims", req)):
            return x
        kind = lot.split("-")[0]
        tests = {"WF": [("Moisture", "%", 14.0, 11 + 2.5 * _h("m", lot)), ("Aflatoxin B1", "µg/kg", 10.0, 1 + 6 * _h("af", lot))],
                 "PO": [("Free fatty acid", "%", 0.25, 0.05 + 0.15 * _h("ffa", lot)), ("Peroxide value", "meq/kg", 10.0, 1 + 6 * _h("pv", lot))],
                 "MS": [("Salmonella", "per 25 g", 0, 0 if _h("sal", lot) > 0.04 else 1), ("Moisture", "%", 10.0, 6 + 3 * _h("ms", lot))],
                 "SG": [("Sulphur dioxide", "mg/kg", 70.0, 10 + 40 * _h("so2", lot))], "OT": [("Moisture", "%", 12.0, 8 + 3 * _h("ot", lot))],
                 "SL": [("Iodine", "ppm", 30.0, 15 + 25 * _h("io", lot))], "PF": [("Overall migration", "mg/dm²", 10.0, 1 + 5 * _h("om", lot))]}.get(kind)
        if tests is None:
            return done("lims", req, {"error": {"code": "LOT_NOT_FOUND", "message": f"No samples for lot {lot}"}}, 404)
        rows = []
        for n, u, lim, v in tests:
            ok = (v <= lim) if n != "Iodine" else (v >= lim)
            rows.append({"name": n, "result": round(v, 2), "unit": u, "limit": lim, "limitType": "min" if n == "Iodine" else "max", "status": "PASS" if ok else "FAIL",
                         "method": "FSSAI manual of methods (demo)"})
        return done("lims", req, [{"sampleId": f"S-{lot}-01", "lot": lot, "receivedAt": _z(_now() - dt.timedelta(hours=30)), "approvedBy": "QC lab (demo)", "tests": rows}])

    # ------------------------------------------------------------------ PXIL / HPX (assumed member feed)
    @r.get("/pxil/api/v1/{exchange}/{market}/prices", tags=["PXIL / HPX"])
    async def pxil(exchange: str, market: str, req: Request, date: str):
        if (x := await gate("pxil", req)):
            return x
        if exchange.upper() not in ("PXIL", "HPX") or market.upper() not in ("DAM", "RTM"):
            return done("pxil", req, {"error": {"code": "INVALID_MARKET", "message": "exchange must be PXIL or HPX, market DAM or RTM"}}, 400)
        try:
            di = (dt.date.fromisoformat(date) - dt.date(1970, 1, 1)).days
        except ValueError:
            return done("pxil", req, {"error": {"code": "INVALID_DATE", "message": "date must be YYYY-MM-DD"}}, 400)
        base = M.exchange_day(di)
        key = "dam" if market.upper() == "DAM" else "rtm"
        bl = [{"block": i + 1, "priceRsMWh": round(b[key] * 1000 * (1.01 + 0.05 * (_h(exchange, date, i) - 0.3)), 2), "volumeMW": round(4 + 30 * _h(exchange, "v", date, i), 1)}
              for i, b in enumerate(base)]
        return done("pxil", req, {"exchange": exchange.upper(), "market": market.upper(), "deliveryDate": date, "unit": "Rs/MWh", "blocks": bl})

    # ------------------------------------------------------------------ Carbon Interface (shipping estimate)
    @r.post("/carboninterface/api/v1/estimates", tags=["Carbon Interface"])
    async def ci(req: Request):
        if (x := await gate("carboninterface", req)):
            return x
        b = await req.json()
        if b.get("type") != "shipping":
            return done("carboninterface", req, {"message": "Only type=shipping is enabled on this key"}, 422)
        w = float(b.get("weight_value", 0)) * (1 if b.get("weight_unit", "t") == "t" else 0.001 if b.get("weight_unit") == "kg" else 0.000453592)
        km = float(b.get("distance_value", 0)) * (1 if b.get("distance_unit", "km") == "km" else 1.609)
        f = {"truck": 0.105, "train": 0.022, "ship": 0.011, "plane": 0.6}.get(b.get("transport_method", "truck"), 0.105)   # kg CO2 per t-km
        kg = w * km * f
        return done("carboninterface", req, {"data": {"id": str(uuid.uuid4()), "type": "estimate", "attributes": {
            "distance_value": b.get("distance_value"), "distance_unit": b.get("distance_unit", "km"), "weight_value": b.get("weight_value"), "weight_unit": b.get("weight_unit", "t"),
            "transport_method": b.get("transport_method", "truck"), "estimated_at": _z(_now()), "carbon_g": round(kg * 1000), "carbon_lb": round(kg * 2.20462, 2), "carbon_kg": round(kg, 2),
            "carbon_mt": round(kg / 1000, 4)}}}, 201)

    # ------------------------------------------------------------------ Schneider EcoStruxure PME (assumed partner API)
    @r.get("/ecostruxure/api/v1/sources/{source}/measurements", tags=["Schneider EcoStruxure"])
    async def eco(source: str, req: Request):
        if (x := await gate("ecostruxure", req)):
            return x
        devs = await _sim_devices()
        sid = {"Main_Incomer_PM8000": "incomer", "Compressor_PM5560": "comp", "Paint_Oven_PM5560": "paint", "Welding_PM5560": "weld"}.get(source)
        if not sid:
            return done("ecostruxure", req, {"error": {"code": "SOURCE_NOT_FOUND", "message": f"Unknown source {source}"}}, 404)
        d = devs.get(sid)
        kw = (d or {}).get("value")
        q = "Good" if d and d.get("online") else "Bad - Comm Failure"
        ts = _z(_now())
        kw = round(kw * (1 + 0.004 * (_h("eco", ts) - 0.5)), 2) if kw is not None else None   # a second meter: small, honest disagreement
        ms = [{"name": "Active Power", "value": kw, "unit": "kW", "timestamp": ts, "quality": q},
              {"name": "Power Factor Total", "value": 0.94 if kw else None, "unit": "", "timestamp": ts, "quality": q},
              {"name": "Frequency", "value": round(50 + 0.04 * (_h("f", ts) - 0.5), 3), "unit": "Hz", "timestamp": ts, "quality": q}]
        if sid == "incomer" and d and d.get("register") is not None:
            ms.append({"name": "Active Energy Delivered (Into Load)", "value": round(d["register"] * 1.0003, 1), "unit": "kWh", "timestamp": ts, "quality": q})
        return done("ecostruxure", req, {"source": source, "device": "PowerLogic " + source.split("_")[-1], "measurements": ms})

    # ------------------------------------------------------------------ OPC UA through a REST gateway
    NODES = {"ns=2;s=PaintOven.BurnerOn": ("paint", lambda kw: kw > 20, "Boolean"), "ns=2;s=PaintOven.ZoneTemp": ("paint", lambda kw: round(40 + kw * 1.9, 1), "Double"),
             "ns=2;s=Compressor.Loaded": ("comp", lambda kw: kw > 25, "Boolean"), "ns=2;s=Compressor.Pressure": ("comp", lambda kw: round(6.2 + kw / 60, 2), "Double"),
             "ns=2;s=WeldBay.ActiveStations": ("weld", lambda kw: int(kw // 9), "Int32"), "ns=2;s=Genset.Running": ("genset", lambda kw: kw > 5, "Boolean")}

    @r.post("/opcua/api/read", tags=["OPC UA gateway"])
    async def opc_read(req: Request):
        if (x := await gate("opcua", req)):
            return x
        b = await req.json()
        devs = await _sim_devices()
        ts = _z(_now()).replace("Z", ".000Z")
        res = []
        for n in b.get("nodesToRead", []):
            nid = n.get("nodeId", "")
            spec = NODES.get(nid)
            if not spec:
                res.append({"statusCode": 0x80340000, "statusText": "BadNodeIdUnknown"})
                continue
            d = devs.get(spec[0])
            if not d or d.get("value") is None or not d.get("online", True):
                res.append({"statusCode": 0x80310000, "statusText": "BadNoCommunication", "serverTimestamp": ts})
                continue
            res.append({"value": {"type": spec[2], "body": spec[1](float(d["value"]))}, "statusCode": 0, "sourceTimestamp": ts, "serverTimestamp": ts})
        return done("opcua", req, {"results": res, "diagnosticInfos": []})

    @r.get("/opcua/api/browse", tags=["OPC UA gateway"])
    async def opc_browse(req: Request):
        if (x := await gate("opcua", req)):
            return x
        return done("opcua", req, {"references": [{"nodeId": k, "browseName": k.split(";s=")[1], "dataType": v[2]} for k, v in NODES.items()]})

    # ------------------------------------------------------------------ AWS IoT Core device shadow
    @r.get("/awsiot/things/{thing}/shadow", tags=["AWS IoT Core"])
    async def shadow(thing: str, req: Request):
        if (x := await gate("awsiot", req)):
            return x
        if thing != "vbw-gateway-01":
            return done("awsiot", req, {"message": f"No shadow exists with name: '{thing}'", "traceId": str(uuid.uuid4())}, 404)
        devs = await _sim_devices()
        online = sum(1 for d in devs.values() if d.get("online"))
        now = int(time.time())
        rep = {"firmware": "2.4.1", "devicesOnline": online, "devicesTotal": len(devs) or 12, "uplink": "4G" if online else "offline", "queueDepth": 0 if online else int(_h("q", now // 60) * 40),
               "lastSeen": now - (1 if devs else 600), "cpuPct": round(12 + 20 * _h("cpu", now // 30), 1)}
        return done("awsiot", req, {"state": {"desired": {"firmware": "2.4.1", "publishIntervalS": 60}, "reported": rep},
                                    "metadata": {"reported": {k: {"timestamp": now} for k in rep}}, "version": 1200 + now // 60 % 1000, "timestamp": now})

    # ------------------------------------------------------------------ Claude Messages API (vision, meter photo)
    @r.post("/anthropic/v1/messages", tags=["Claude"])
    async def claude(req: Request):
        if (x := await gate("claude", req)):
            return x
        if not req.headers.get("anthropic-version"):
            return done("claude", req, {"type": "error", "error": {"type": "invalid_request_error", "message": "anthropic-version header is required"}}, 400)
        b = await req.json()
        img = None
        for m in b.get("messages", []):
            for c in (m.get("content") if isinstance(m.get("content"), list) else []):
                if c.get("type") == "image":
                    img = c.get("source", {}).get("data")
        if not img:
            return done("claude", req, {"type": "error", "error": {"type": "invalid_request_error", "message": "Expected an image content block"}}, 400)
        inc = await sim_incomer()
        sha = hashlib.sha256(base64.b64decode(img)).hexdigest()
        reading = round(inc["register"], 1) if inc and inc.get("register") is not None else round(4_800_000 + 50_000 * _h("cl", sha), 1)
        text = ('{"meter_type": "HT trivector (DLMS)", "register": "kWh import (1.8.0)", "reading": %s, "unit": "kWh", "legible": true, "confidence": %.2f}'
                % (reading, 0.9 + 0.08 * _h("conf", sha)))
        return done("claude", req, {"id": f"msg_{secrets.token_hex(12)}", "type": "message", "role": "assistant", "model": b.get("model", "claude"),
                                    "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "stop_sequence": None,
                                    "usage": {"input_tokens": 1450 + int(_h("tok", sha) * 300), "output_tokens": 48}})

    # ------------------------------------------------------------------ ULIP (VAHAN)
    @r.post("/ulip/v1.0.0/user/login", tags=["ULIP"])
    async def ulip_login(req: Request):
        b = await req.json()
        if (b.get("username"), b.get("password")) != KEYS["ulip"]:
            return JSONResponse({"response": None, "error": "true", "code": "401", "message": "Invalid credentials"}, status_code=401)
        return {"response": {"id": _issue("ulip")}, "error": "false", "code": "200", "message": "Success"}

    @r.post("/ulip/v1.0.0/VAHAN/01", tags=["ULIP"])
    async def vahan(req: Request):
        if (x := await gate("ulip", req)):
            return x
        b = await req.json()
        v = re.sub(r"\s", "", str(b.get("vehiclenumber", "")).upper())
        if not re.fullmatch(r"[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{4}", v):
            return done("ulip", req, {"response": [{"responseStatus": "FAILURE", "response": None}], "error": "true", "code": "400", "message": "Invalid vehicle number"}, 400)
        gvw = [16200, 25000, 31000, 37000][int(_h("gvw", v) * 4)]
        rc = {"rc_regn_no": v, "rc_regn_dt": f"{2017 + int(_h('yr', v) * 7)}-0{1 + int(_h('mo', v) * 9)}-15", "rc_owner_name": "M/S DEMO ROADLINES", "rc_vch_catg": "HGV",
              "rc_vh_class_desc": "Goods Carrier", "rc_maker_desc": "DEMO MOTORS LTD", "rc_fuel_desc": "DIESEL", "rc_norms_desc": "BHARAT STAGE VI" if _h("bs", v) > 0.35 else "BHARAT STAGE IV",
              "rc_gvw": str(gvw), "rc_unld_wt": str(int(gvw * 0.33)), "rc_fit_upto": f"{_now().year + 1}-03-31", "rc_status": "ACTIVE"}
        return done("ulip", req, {"response": [{"responseStatus": "SUCCESS", "response": rc}], "error": "false", "code": "200", "message": "Success"})

    # ------------------------------------------------------------------ MCA company master (provider format)
    @r.post("/mca/v1/company/master-data", tags=["MCA (via provider)"])
    async def mca(req: Request):
        if (x := await gate("mca", req)):
            return x
        b = await req.json()
        cin = str(b.get("cin", "")).upper()
        if not re.fullmatch(r"[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}", cin):
            return done("mca", req, {"error": {"code": "INVALID_CIN", "message": "CIN must be 21 characters, e.g. U28999JH2009PTC012345"}}, 422)
        name = M.NAMES[int(_h("mca", cin) * len(M.NAMES))] + " Private Limited"
        inc = dt.date(int(cin[8:12]), 1 + int(_h("m", cin) * 12), 1 + int(_h("d", cin) * 27))
        return done("mca", req, {"cin": cin, "company_name": name.upper(), "company_status": "Active", "company_category": "Company limited by Shares",
                                 "class_of_company": "Private" if cin[12:15] == "PTC" else "Public", "date_of_incorporation": inc.isoformat(),
                                 "authorised_capital": 5_000_000, "paid_up_capital": int(2_000_000 + 3_000_000 * _h("cap", cin)), "roc": "RoC-Ranchi" if cin[6:8] == "JH" else "RoC",
                                 "registered_address": "Plot 14, Phase 3, Industrial Area, Jamshedpur, Jharkhand 831013 (demo)", "last_agm_date": f"{_now().year - 1}-09-28",
                                 "directors": [{"din": f"0{7000000 + int(_h('din', cin, i) * 999999)}", "name": n, "designation": d, "appointment_date": inc.isoformat()}
                                               for i, (n, d) in enumerate((("Demo Director One", "Managing Director"), ("Demo Director Two", "Director")))]})

    # ------------------------------------------------------------------ GS1 India DataKart (assumed)
    @r.get("/gs1/datakart/v1/products/{gtin}", tags=["GS1 India"])
    async def gs1(gtin: str, req: Request):
        if (x := await gate("gs1", req)):
            return x
        if not re.fullmatch(r"\d{13}|\d{14}", gtin) or _gtin_check(gtin[:-1]) != gtin[-1]:
            return done("gs1", req, {"error": {"code": "INVALID_GTIN", "message": "GTIN check digit is wrong"}}, 422)
        p = GTINS.get(gtin)
        if not p:
            return done("gs1", req, {"error": {"code": "NOT_FOUND", "message": "GTIN not registered in DataKart"}}, 404)
        return done("gs1", req, {"gtin": gtin, **p, "countryOfOrigin": "India", "companyName": "Annapurna Foods (demo co-packer for brand owners)", "gpcCategory": "10000045 - Crisps/Snacks",
                                 "digitalLink": f"https://id.gs1.org/01/{gtin}", "lastModified": _z(_now() - dt.timedelta(days=40))})

    app.include_router(r)


def _gtin_check(body: str) -> str:
    s = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(body)))
    return str((10 - s % 10) % 10)


def gtin_for(sku: str) -> str:
    body = {"MC50": "890100000101", "GB100": "890100000102", "OD200": "890100000103"}[sku]
    return body + _gtin_check(body)


GTINS = {gtin_for("MC50"): {"brandName": "Brand A", "productDescription": "Masala crisps 50 g", "netContent": {"value": 50, "unit": "g"}, "sku": "MC50"},
         gtin_for("GB100"): {"brandName": "Brand B", "productDescription": "Glucose biscuits 100 g", "netContent": {"value": 100, "unit": "g"}, "sku": "GB100"},
         gtin_for("OD200"): {"brandName": "Brand B", "productDescription": "Oat digestive 200 g", "netContent": {"value": 200, "unit": "g"}, "sku": "OD200"}}

SUPPLIERS = [("Sunrise Steel Traders", "20"), ("Kolhan Metal Distributors", "20"), ("Eastern Coil Centre", "19")]
HINDI = {"डीज़ल": "diesel", "डीजल": "diesel", "एलपीजी": "lpg", "पेंट": "paint", "थिनर": "thinner", "लीटर": "litre", "किलो": "kg", "स्लिप": "slip",
         "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5", "छह": "6", "सात": "7", "आठ": "8", "नौ": "9", "दस": "10", "उन्नीस": "19", "बीस": "20",
         "बाईस": "22", "तीस": "30", "चालीस": "40", "पचास": "50", "सी": "C", "एच": "H"}
# Romanised Hindi, as typed on a keyboard without a Hindi layout ("LPG unnees kilo")
HINDI.update({"dizel": "diesel", "dijal": "diesel", "litar": "litre", "kilo": "kg", "ek": "1", "teen": "3", "char": "4", "paanch": "5", "panch": "5",
              "chhah": "6", "saat": "7", "aath": "8", "nau": "9", "das": "10", "unnees": "19", "unnis": "19", "bees": "20", "bais": "22", "baees": "22",
              "tees": "30", "chalees": "40", "chalis": "40", "pachaas": "50", "pachas": "50"})


def _hi_to_en(s: str) -> str:
    """The mock's 'translation': word by word, then joins slip codes (C H 2 2 9 1 → CH-2291)."""
    words = [HINDI.get(w, HINDI.get(w.lower(), w)) for w in s.split()]
    out = " ".join(words)
    out = re.sub(r"slip ((?:[A-Z] )+)((?:\d ?)+)", lambda m: "slip " + m.group(1).replace(" ", "") + "-" + m.group(2).replace(" ", ""), out)
    return out.strip()


def _ewbs(d: dt.date, gstin: str) -> list[dict]:
    """Inbound steel e-way bills generated by suppliers for this GSTIN on a day (0–2, deterministic)."""
    out = []
    n = 0 if d.weekday() == 6 else (1 if _h("ewbn", d.isoformat()) < 0.6 else 2)
    for i in range(n):
        name, st = SUPPLIERS[int(_h("ewbs", d.isoformat(), i) * len(SUPPLIERS))]
        sup = M.gstin_with_checksum(f"{st}AAB{'CSK'[i]}{'TUV'[i]}{4300 + int(_h('g', name) * 600):04d}{'PQR'[i]}1Z")
        t = round(3.0 + 3.0 * _h("ewbq", d.isoformat(), i), 2)
        val = round(t * 1000 * (58 + 6 * _h("ewbp", d.isoformat(), i)))
        km = 18 + int(_h("km", name) * 160)
        ewb = 251_000_000_000 + int(_h("ewbno", d.isoformat(), i) * 899_999_999)
        out.append({"ewbNo": ewb, "ewayBillDate": f"{d.strftime('%d/%m/%Y')} {8 + 3 * i:02d}:{int(_h('mm', ewb) * 59):02d}:00 AM", "genMode": "API", "userGstin": sup, "supplyType": "O",
                    "subSupplyType": "1", "docType": "INV", "docNo": f"INV/{d.strftime('%y%m')}/{int(_h('inv', ewb) * 9000) + 1000}", "docDate": d.strftime("%d/%m/%Y"),
                    "fromGstin": sup, "fromTrdName": name.upper() + " (DEMO)", "toGstin": gstin, "toTrdName": "VARDHAN BODY WORKS (DEMO)", "totInvValue": round(val * 1.18, 2),
                    "totalValue": val, "cgstValue": round(val * 0.09, 2) if st == "20" else 0, "sgstValue": round(val * 0.09, 2) if st == "20" else 0,
                    "igstValue": 0 if st == "20" else round(val * 0.18, 2), "transDistance": str(km), "vehicleNo": f"JH05{'ABC'[i]}{'XYZ'[i]}{1000 + int(_h('veh', ewb) * 8999)}",
                    "transMode": "1", "status": "ACT", "validUpto": (d + dt.timedelta(days=1 + km // 200)).strftime("%d/%m/%Y 11:59:00 PM"),
                    "itemList": [{"itemNo": 1, "productName": "HR STEEL SHEET", "productDesc": "Hot rolled sheet IS 2062 E250, 3.15 mm", "hsnCode": 7208, "quantity": t,
                                  "qtyUnit": "MTS", "taxableAmount": val}]})
    return out
