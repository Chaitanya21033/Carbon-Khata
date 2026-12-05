"""External APIs behind one resilient client.

Every provider has: a base URL + credentials from .env (defaults = local mock hub on :9000), a timeout, retries
with exponential backoff that honour Retry-After on 429/5xx, a circuit breaker (opens after 3 consecutive
failures for 60 s), last-good caching, and a fallback so the product keeps working when a provider is down.
Measured latency, jitter, success rate and the last error feed the "Data sources" panel.
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import re
import threading
import time
import uuid
from collections import deque
from typing import Any, Callable, Optional

import httpx

from ..config import settings
from ..domain.grid import market_day

log = logging.getLogger("carbonkhata.integrations")
SITE = {"lat": 22.8, "lon": 86.18, "name": "Jamshedpur", "zone": "IN-EA"}


class ProviderError(Exception):
    def __init__(self, msg: str, status: Optional[int] = None):
        super().__init__(msg)
        self.status = status


class Provider:
    def __init__(self, pid: str, name: str, base: Callable[[], str], headers: Callable[[], dict], timeout: float, retries: int = 2):
        self.id, self.name, self._base, self._headers, self.timeout, self.retries = pid, name, base, headers, timeout, retries
        self.samples: deque = deque(maxlen=200)    # (ms, ok)
        self.fail_streak = 0
        self.open_until = 0.0
        self.last_error: Optional[str] = None
        self.last_ok: Optional[float] = None
        self.calls = 0
        self._lock = threading.Lock()

    @property
    def base(self) -> str:
        return self._base().rstrip("/")

    @property
    def mode(self) -> str:
        return "mock" if self.base.startswith(settings.mock_hub_url.rstrip("/")) else "live"

    def request(self, method: str, path: str, **kw) -> httpx.Response:
        if time.monotonic() < self.open_until:
            raise ProviderError(f"circuit open after repeated failures (retrying in {int(self.open_until - time.monotonic())} s)")
        url = path if path.startswith("http") else f"{self.base}{path}"
        headers = {**self._headers(), **kw.pop("headers", {})}
        err: Optional[str] = None
        status: Optional[int] = None
        for attempt in range(self.retries + 1):
            t0 = time.perf_counter()
            try:
                with httpx.Client(timeout=self.timeout) as c:
                    r = c.request(method, url, headers=headers, **kw)
                ms = (time.perf_counter() - t0) * 1000
                self.calls += 1
                if r.status_code == 429 or r.status_code >= 500:
                    self._sample(ms, False)
                    status, err = r.status_code, f"HTTP {r.status_code}"
                    wait = min(float(r.headers.get("Retry-After", 0) or 0), 3.0) or min(0.3 * 2 ** attempt, 2.0)
                    if attempt < self.retries:
                        time.sleep(wait)
                    continue
                self._sample(ms, r.status_code < 400)
                with self._lock:
                    self.fail_streak = 0
                    self.last_ok = time.time()
                    if r.status_code >= 400:
                        self.last_error = f"HTTP {r.status_code}"
                return r
            except httpx.TimeoutException:
                self._sample((time.perf_counter() - t0) * 1000, False)
                err = f"timeout after {self.timeout:g} s"
            except httpx.HTTPError as e:
                self._sample((time.perf_counter() - t0) * 1000, False)
                err = f"{type(e).__name__}: cannot reach {self.base.split('/')[2] if '//' in self.base else self.base}"
            if attempt < self.retries:
                time.sleep(min(0.3 * 2 ** attempt, 2.0))
        with self._lock:
            self.fail_streak += 1
            self.last_error = err
            if self.fail_streak >= 3:
                self.open_until = time.monotonic() + 60
        raise ProviderError(err or "request failed", status)

    def reset(self):
        """Close the circuit and forget measurements (tests, or after fixing a provider's settings)."""
        with self._lock:
            self.samples.clear()
            self.fail_streak, self.open_until, self.last_error, self.last_ok, self.calls = 0, 0.0, None, None, 0

    def _sample(self, ms: float, ok: bool):
        with self._lock:
            self.samples.append((ms, ok))

    def stats(self) -> dict:
        s = list(self.samples)
        lat = sorted(m for m, _ in s)
        q = lambda p: round(lat[min(len(lat) - 1, int(p * len(lat)))]) if lat else None
        seq = [m for m, _ in s]
        jitter = round(sum(abs(a - b) for a, b in zip(seq, seq[1:])) / (len(seq) - 1)) if len(seq) > 2 else None
        ok = sum(1 for _, o in s if o)
        state = "down" if time.monotonic() < self.open_until else ("degraded" if s and ok / len(s) < 0.95 else "ok")
        return {"mode": self.mode, "base": self.base, "calls": self.calls, "p50": q(0.5), "p95": q(0.95), "jitterMs": jitter,
                "successRate": round(ok / len(s), 3) if s else None, "state": state, "lastError": self.last_error,
                "lastOk": dt.datetime.fromtimestamp(self.last_ok, dt.timezone.utc).isoformat() if self.last_ok else None}


def _bearer(key: Callable[[], str]) -> Callable[[], dict]:
    return lambda: {"Authorization": f"Bearer {key()}"} if key() else {}


S = settings
PROVIDERS: dict[str, Provider] = {
    "weather": Provider("weather", "Open-Meteo solar forecast", lambda: S.open_meteo_url, dict, 8),
    "emaps": Provider("emaps", "Electricity Maps grid carbon", lambda: S.electricitymaps_url, lambda: {"auth-token": S.electricitymaps_api_key}, 8),
    "iex": Provider("iex", "IEX market prices (member API)", lambda: S.iex_api_url, _bearer(lambda: S.iex_api_key), 6, retries=1),
    "smartmeter": Provider("smartmeter", "Smart-meter head-end (HES)", lambda: S.smart_meter_api_url, _bearer(lambda: S.smart_meter_api_key), 10, retries=1),
    "kyb": Provider("kyb", "GSTIN & Udyam verification (Cashfree)", lambda: S.kyb_api_url, lambda: {"x-client-id": S.kyb_client_id, "x-client-secret": S.kyb_client_secret}, 10, retries=1),
    "openadr": Provider("openadr", "DISCOM demand response (OpenADR 3)", lambda: S.openadr_vtn_url, dict, 6, retries=1),
    "nasa": Provider("nasa", "NASA POWER solar climatology", lambda: S.nasa_power_url, dict, 25, retries=1),
    "whatsapp": Provider("whatsapp", "WhatsApp Cloud API", lambda: S.whatsapp_graph_url, _bearer(lambda: S.whatsapp_token), 10, retries=1),
    "fx": Provider("fx", "FX reference rate (EUR→INR)", lambda: S.fx_api_url, dict, 6),
    "climatiq": Provider("climatiq", "Climatiq emission factors", lambda: S.climatiq_url, _bearer(lambda: S.climatiq_api_key), 10, retries=1),
}
_cache: dict[str, tuple[float, Any]] = {}


def cached(key: str, ttl: float, fn: Callable[[], Any], fallback: Callable[[Exception], Any]) -> Any:
    """Fresh value within ttl; on failure the last good value (marked stale); else the fallback."""
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    try:
        v = fn()
        _cache[key] = (time.time(), v)
        return v
    except (ProviderError, KeyError, ValueError, TypeError) as e:
        if hit:
            return {**hit[1], "stale": True, "note": f"{hit[1].get('note', '')} · showing the last good value ({e})"} if isinstance(hit[1], dict) else hit[1]
        return fallback(e)


def _src(pid: str) -> str:
    return "live" if PROVIDERS[pid].mode == "live" else "mock"


# ---------------- solar forecast (Open-Meteo) ----------------
def simulated_solar() -> list[dict]:
    start = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0)
    out = []
    for i in range(48):
        d = start + dt.timedelta(hours=i)
        h = (d.hour + 5.5) % 24
        sun = max(0.0, math.sin((math.pi * (h - 6.2)) / 12.6))
        cloud = 20 + 25 * max(0.0, math.sin(i / 7))
        out.append({"time": d.isoformat(), "ghi": round(820 * sun * (1 - cloud / 160)), "cloud": round(cloud)})
    return out


def solar_forecast(force: bool = False) -> dict:
    def fetch():
        r = PROVIDERS["weather"].request("GET", "/forecast", params={"latitude": SITE["lat"], "longitude": SITE["lon"], "hourly": "shortwave_radiation,cloud_cover",
                                                                    "forecast_days": 2, "timezone": "Asia/Kolkata"})
        if r.status_code != 200:
            raise ProviderError(r.json().get("reason", f"HTTP {r.status_code}"), r.status_code)
        j = r.json()
        hours = [{"time": t, "ghi": j["hourly"]["shortwave_radiation"][i] or 0, "cloud": j["hourly"]["cloud_cover"][i] or 0} for i, t in enumerate(j["hourly"]["time"])]
        return {"source": _src("weather"), "hours": hours, "note": f"Open-Meteo{' (mock)' if _src('weather') == 'mock' else ''} forecast for {SITE['name']}, fetched {dt.datetime.now().strftime('%H:%M')}"}
    if force:
        _cache.pop("solar", None)
    return cached("solar", 3600, fetch, lambda e: {"source": "simulated", "hours": simulated_solar(), "note": f"Forecast unavailable ({e}); modelled clear-sky curve shown."})


def pv_kwh(hours: list[dict], kwp: float) -> float:
    return sum((h["ghi"] / 1000) * kwp * 0.8 for h in hours)


# ---------------- grid carbon (Electricity Maps) ----------------
def grid_carbon(simulated_g: float = 710) -> dict:
    if not settings.electricitymaps_api_key:
        return {"source": "needs_key", "gPerKwh": simulated_g, "zone": SITE["zone"], "note": "Add ELECTRICITYMAPS_API_KEY to .env to use the live figure. Using the CEA factor."}

    def fetch():
        r = PROVIDERS["emaps"].request("GET", "/carbon-intensity/latest", params={"zone": SITE["zone"]})
        if r.status_code != 200:
            raise ProviderError(str(r.json()), r.status_code)
        j = r.json()
        return {"source": _src("emaps"), "gPerKwh": j["carbonIntensity"], "zone": j["zone"], "datetime": j.get("datetime"), "isEstimated": j.get("isEstimated"),
                "note": f"Electricity Maps{' (mock)' if _src('emaps') == 'mock' else ''}, zone {j['zone']}, {j.get('emissionFactorType', 'lifecycle')}"}
    return cached("emaps", 900, fetch, lambda e: {"source": "simulated", "gPerKwh": simulated_g, "zone": SITE["zone"], "note": f"Live call failed ({e}); using the CEA factor."})


# ---------------- market prices (IEX member API) ----------------
class IexAdapter:
    """Prices from the exchange feed (₹/MWh → ₹/kWh) merged with the grid-context fields of the market model
    (regional demand, solar, stress, marginal EF come from grid operators, not from IEX). Falls back to the model."""
    name = "iex"

    def __init__(self):
        self.days: dict[int, list[dict]] = {}

    def day(self, day_index: int) -> list[dict]:
        if day_index in self.days:
            return self.days[day_index]
        base = market_day(day_index, 0)
        date = (dt.date(1970, 1, 1) + dt.timedelta(days=day_index)).isoformat()
        try:
            seg = {}
            for s in ("DAM", "GDAM", "RTM"):
                r = PROVIDERS["iex"].request("GET", f"/markets/{s}/prices", params={"date": date})
                if r.status_code != 200:
                    raise ProviderError(f"{s}: HTTP {r.status_code}", r.status_code)
                seg[s] = {b["block"]: b["mcpRsMWh"] / 1000 for b in r.json()["blocks"]}
            out = [{**b, "dam": round(seg["DAM"][i + 1], 2), "gdam": round(seg["GDAM"][i + 1], 2), "rtm": round(seg["RTM"][i + 1], 2), "priceSource": _src("iex")} for i, b in enumerate(base)]
        except (ProviderError, KeyError, ValueError) as e:
            log.warning("IEX feed unavailable for %s (%s); using the market model", date, e)
            out = [{**b, "priceSource": "model"} for b in base]
        self.days[day_index] = out
        if len(self.days) > 10:
            self.days.pop(min(self.days))
        return out


_iex = IexAdapter()


def market_adapter() -> IexAdapter:
    return _iex


# ---------------- smart meter (HES) ----------------
def smart_meter_latest(meter_id: str) -> dict | None:
    try:
        r = PROVIDERS["smartmeter"].request("GET", f"/meters/{meter_id}/registers")
    except ProviderError as e:
        return {"error": str(e)}
    if r.status_code != 200:
        return {"error": f"HES answered HTTP {r.status_code}"}
    j = r.json()
    reg = {x["obis"]: x for x in j["registers"]}
    imp = reg.get("1.0.1.8.0.255", {})
    return {"meter": j["meterId"], "value": imp.get("value"), "unit": imp.get("unit", "kWh"), "obis": "1.0.1.8.0.255", "readAt": j.get("readAt"), "confidence": 1.0,
            "meterType": j.get("meterType"), "communication": j.get("communication", {}).get("status"), "kw": reg.get("1.0.1.7.0.255", {}).get("value"),
            "source": "smart_meter_api", "mode": _src("smartmeter")}


# ---------------- GSTIN / Udyam (Cashfree) ----------------
STATE = {"20": "Jharkhand", "21": "Odisha", "27": "Maharashtra", "29": "Karnataka", "06": "Haryana", "09": "Uttar Pradesh", "24": "Gujarat", "33": "Tamil Nadu", "19": "West Bengal", "07": "Delhi"}


def verify_gstin(g: str) -> dict:
    v = g.strip().upper()
    try:
        r = PROVIDERS["kyb"].request("POST", "/gstin", json={"GSTIN": v})
    except ProviderError as e:
        ok = bool(re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", v))
        return {"ok": ok, "source": "fallback", "note": f"Verification service unavailable ({e}). Format {'looks valid' if ok else 'is invalid'}; verify again later."}
    j = r.json()
    if r.status_code == 400:
        return {"ok": False, "source": _src("kyb"), "note": j.get("message", "Invalid GSTIN")}
    if r.status_code != 200:
        return {"ok": False, "source": _src("kyb"), "note": f"Verification failed: {j.get('message', r.status_code)}"}
    if not j.get("valid"):
        return {"ok": False, "source": _src("kyb"), "note": j.get("message", "GSTIN not found")}
    return {"ok": j.get("gst_in_status") == "Active", "name": j.get("legal_name_of_business"), "status": j.get("gst_in_status"), "state": STATE.get(v[:2], j.get("principal_place_split_address", {}).get("state")),
            "constitution": j.get("constitution_of_business"), "registered": j.get("date_of_registration"), "address": j.get("principal_place_address"), "referenceId": j.get("reference_id"),
            "source": _src("kyb"), "note": f"Checked with Cashfree{' (mock)' if _src('kyb') == 'mock' else ''}: {j.get('message')}, status {j.get('gst_in_status')}."}


def verify_udyam(u: str) -> dict:
    try:
        r = PROVIDERS["kyb"].request("POST", "/udyam", json={"verification_id": f"ck-{uuid.uuid4().hex[:16]}", "udyam": u.strip().upper()})
    except ProviderError as e:
        ok = bool(re.fullmatch(r"UDYAM-[A-Z]{2}-\d{2}-\d{7}", u.strip().upper()))
        return {"ok": ok, "source": "fallback", "note": f"Verification service unavailable ({e}). Format {'looks valid' if ok else 'is invalid'}."}
    j = r.json()
    if r.status_code != 200:
        return {"ok": False, "source": _src("kyb"), "note": j.get("message", f"HTTP {r.status_code}")}
    st = j.get("status")
    if st != "SUCCESS":
        return {"ok": False, "source": _src("kyb"), "note": {"UDYAM_NOT_FOUND": "No Udyam registration with this number.", "UDYAM_IS_CANCELLED": "This Udyam registration is cancelled."}.get(st, st)}
    return {"ok": True, "status": f"Registered · {j.get('enterprise_type')} · {j.get('major_activity')}", "name": j.get("enterprise_name"), "enterpriseType": j.get("enterprise_type"),
            "nic": (j.get("nic_codes") or [{}])[0].get("nic_5_description"), "source": _src("kyb"), "note": f"Checked with Cashfree{' (mock)' if _src('kyb') == 'mock' else ''}: classification {j.get('classification_year')}."}


# ---------------- NASA POWER (long-term solar resource) ----------------
def solar_potential(kwp: float = 250, lat: float = SITE["lat"], lon: float = SITE["lon"]) -> dict:
    def fetch():
        r = PROVIDERS["nasa"].request("GET", "/temporal/climatology/point", params={"parameters": "ALLSKY_SFC_SW_DWN", "community": "RE", "latitude": lat, "longitude": lon, "format": "JSON"})
        if r.status_code != 200:
            raise ProviderError(f"HTTP {r.status_code}", r.status_code)
        p = r.json()["properties"]["parameter"]["ALLSKY_SFC_SW_DWN"]
        ann = p["ANN"]
        return {"source": _src("nasa"), "annualKwhPerM2Day": ann, "monthly": {k: v for k, v in p.items() if k != "ANN"}, "kwp": kwp,
                "expectedMwhPerYear": round(ann * 365 * kwp * 0.8 / 1000, 1), "note": f"NASA POWER{' (mock)' if _src('nasa') == 'mock' else ''} 20-year climatology, performance ratio 0.8"}
    return cached(f"nasa:{lat}:{lon}:{kwp}", 86400 * 7, fetch, lambda e: {"source": "simulated", "annualKwhPerM2Day": 4.8, "kwp": kwp, "expectedMwhPerYear": round(4.8 * 365 * kwp * 0.8 / 1000, 1),
                                                                         "note": f"NASA POWER unavailable ({e}); regional average used."})


# ---------------- FX (EUR→INR, for CBAM files) ----------------
def fx_inr_per_eur() -> dict:
    def fetch():
        r = PROVIDERS["fx"].request("GET", "/latest", params={"base": "EUR", "symbols": "INR"})
        if r.status_code != 200:
            raise ProviderError(f"HTTP {r.status_code}", r.status_code)
        j = r.json()
        return {"source": _src("fx"), "inrPerEur": j["rates"]["INR"], "date": j["date"], "note": "ECB reference rate (RBI/FBIL publish no API)"}
    return cached("fx", 6 * 3600, fetch, lambda e: {"source": "simulated", "inrPerEur": None, "date": None, "note": f"FX unavailable ({e})"})


# ---------------- Climatiq (factor cross-check) ----------------
def climatiq_estimate(activity_id: str, parameters: dict) -> dict:
    r = PROVIDERS["climatiq"].request("POST", "/estimate", json={"emission_factor": {"activity_id": activity_id, "data_version": "^21"}, "parameters": parameters})
    j = r.json()
    if r.status_code != 200:
        raise ProviderError(j.get("message", f"HTTP {r.status_code}"), r.status_code)
    return {**j, "mode": _src("climatiq")}


# ---------------- OpenADR 3 VEN (poll the DISCOM's VTN for demand-response events) ----------------
_oa = {"token": None, "exp": 0.0, "seen": set()}


def _oa_headers() -> dict:
    if not _oa["token"] or time.time() > _oa["exp"] - 60:
        r = PROVIDERS["openadr"].request("POST", "/auth/token", data={"grant_type": "client_credentials", "client_id": settings.openadr_client_id, "client_secret": settings.openadr_client_secret})
        if r.status_code != 200:
            raise ProviderError(f"token: HTTP {r.status_code}", r.status_code)
        j = r.json()
        _oa.update(token=j["access_token"], exp=time.time() + int(j.get("expires_in", 3600)))
    return {"Authorization": f"Bearer {_oa['token']}"}


def openadr_poll() -> list[dict]:
    """New DR events since the last poll (each returned once)."""
    r = PROVIDERS["openadr"].request("GET", "/events", headers=_oa_headers(), params={"limit": 20})
    if r.status_code == 401:
        _oa["token"] = None
        return []
    if r.status_code != 200:
        raise ProviderError(f"HTTP {r.status_code}", r.status_code)
    new = [e for e in r.json() if e["id"] not in _oa["seen"]]
    for e in new:
        _oa["seen"].add(e["id"])
    return new


def iso_duration_minutes(d: str) -> int:
    m = re.fullmatch(r"P(?:T(?:(\d+)H)?(?:(\d+)M)?)", d or "")
    return (int(m.group(1) or 0) * 60 + int(m.group(2) or 0)) if m else 45


# ---------------- WhatsApp ----------------
def whatsapp_send(to: str, body: str) -> bool:
    try:
        r = PROVIDERS["whatsapp"].request("POST", f"/{settings.whatsapp_phone_number_id}/messages",
                                          json={"messaging_product": "whatsapp", "recipient_type": "individual", "to": to, "type": "text", "text": {"preview_url": False, "body": body}})
        return r.status_code == 200
    except ProviderError as e:
        log.warning("WhatsApp send failed: %s", e)
        return False


def whatsapp_media(media_id: str) -> tuple[bytes, str]:
    r = PROVIDERS["whatsapp"].request("GET", f"/{media_id}")
    if r.status_code != 200:
        raise ProviderError(f"media meta HTTP {r.status_code}", r.status_code)
    meta = r.json()
    d = PROVIDERS["whatsapp"].request("GET", meta["url"])
    if d.status_code != 200:
        raise ProviderError(f"media download HTTP {d.status_code}", d.status_code)
    return d.content, meta.get("mime_type", "image/jpeg")


# ---------------- status for the UI ----------------
META = [
    ("smartmeter", "Smart meters (head-end system)", "DISCOM / AMISP HES, DLMS-COSEM over REST", "Main incomer cumulative kWh, kVAh, kW, PF"),
    ("weather", "Solar forecast", "Open-Meteo", "48-hour irradiance for the EMS"),
    ("nasa", "Long-term solar resource", "NASA POWER", "20-year irradiance climatology: solar sizing and expected yield"),
    ("emaps", "Grid carbon intensity", "Electricity Maps (zone IN-EA)", "Live gCO₂/kWh for the regional grid"),
    ("iex", "IEX market prices", "IEX member API via a trading member", "DAM, G-DAM and RTM clearing prices per 15-min block"),
    ("openadr", "DISCOM demand response", "OpenADR 3.0 VTN", "Load-reduction calls the EMS answers automatically"),
    ("kyb", "GSTIN & Udyam checks", "Cashfree Verification Suite", "Verify a supplier at onboarding"),
    ("whatsapp", "WhatsApp capture", "Meta WhatsApp Cloud API", "Operators send photos and entries by WhatsApp"),
    ("fx", "FX reference rate", "Frankfurter (ECB reference)", "EUR→INR for CBAM-style files"),
    ("climatiq", "Emission-factor cross-check", "Climatiq", "Cross-check library factors (steel, grid, diesel)"),
]


# Providers that need credentials: True when they are configured (the mock hub's keys count when the URL is the hub's).
NEEDS_KEY: dict[str, Callable[[], bool]] = {
    "emaps": lambda: bool(S.electricitymaps_api_key), "iex": lambda: bool(S.iex_api_key), "smartmeter": lambda: bool(S.smart_meter_api_key),
    "kyb": lambda: bool(S.kyb_client_id and S.kyb_client_secret), "openadr": lambda: bool(S.openadr_client_id and S.openadr_client_secret),
    "whatsapp": lambda: bool(S.whatsapp_token and S.whatsapp_phone_number_id), "climatiq": lambda: bool(S.climatiq_api_key),
}


def sources() -> list[dict]:
    out = []
    for pid, name, provider, role in META:
        st = PROVIDERS[pid].stats()
        status = "needs_key" if not NEEDS_KEY.get(pid, lambda: True)() else ("live" if st["mode"] == "live" and st["state"] != "down" else
                                                                              "mock" if st["state"] != "down" else "down")
        note = f"{'Mock API on this laptop' if st['mode'] == 'mock' else 'Live service'} · {st['base']}"
        if st["lastError"] and st["state"] != "ok":
            note += f" · last error: {st['lastError']}"
        out.append({"id": pid, "name": name, "provider": provider, "role": role, "status": status, "note": note, "stats": st})
    out.append({"id": "otp", "name": "Sign-in codes", "provider": "E-mail / SMS gateway", "role": "One-time passwords", "status": "simulated" if not settings.smtp_url else "live",
                "note": "Sign-in codes print to the API console (dev)." if not settings.smtp_url else "SMTP configured", "stats": None})
    return out


PROBES: dict[str, Callable[[], Any]] = {
    "weather": lambda: solar_forecast(force=True),
    "emaps": lambda: (_cache.pop("emaps", None), grid_carbon())[1],
    "iex": lambda: (lambda d: {"blocks": len(d), "priceSource": d[0]["priceSource"], "block73": d[72]})(IexAdapter().day(int(time.time() // 86400))),
    "smartmeter": lambda: smart_meter_latest("incomer"),
    "kyb": lambda: verify_gstin("20AAACV1234F1Z3"),
    "openadr": lambda: {"programs": PROVIDERS["openadr"].request("GET", "/programs", headers=_oa_headers()).json()},
    "nasa": lambda: (_cache.pop(f"nasa:{SITE['lat']}:{SITE['lon']}:250", None), solar_potential())[1],
    "whatsapp": lambda: {"sent": whatsapp_send("919800000001", "Test message from CarbonKhata (Data sources → Test)")},
    "fx": lambda: (_cache.pop("fx", None), fx_inr_per_eur())[1],
    "climatiq": lambda: climatiq_estimate("metals-type_steel_section", {"weight": 3.2, "weight_unit": "t"}),
}


def probe(pid: str) -> dict:
    if pid not in PROBES:
        raise KeyError(pid)
    t0 = time.perf_counter()
    try:
        res = PROBES[pid]()
        ok = not (isinstance(res, dict) and (res.get("error") or res.get("source") in ("simulated", "fallback")))
        return {"ok": ok, "ms": round((time.perf_counter() - t0) * 1000), "result": res, "stats": PROVIDERS[pid].stats()}
    except ProviderError as e:
        return {"ok": False, "ms": round((time.perf_counter() - t0) * 1000), "error": str(e), "stats": PROVIDERS[pid].stats()}
