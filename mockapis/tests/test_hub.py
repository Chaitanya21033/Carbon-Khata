"""The dummy APIs answer in the real providers' formats, enforce auth and rate limits, and can be broken on purpose."""
import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from mockapis.hub import chaos
from mockapis.hub.main import app
from mockapis.hub.models import exchange_day, gstin_checksum_ok, gstin_with_checksum

c = TestClient(app)
CF = {"x-client-id": "mock-client-id", "x-client-secret": "mock-client-secret"}


@pytest.fixture(autouse=True)
def _reset():
    for pid in chaos.STATE:
        c.patch(f"/_admin/api/providers/{pid}", json={"reset": True})
    yield


def test_open_meteo_columnar_format():
    r = c.get("/open-meteo/v1/forecast", params={"latitude": 22.8, "longitude": 86.1, "hourly": "shortwave_radiation,cloud_cover", "forecast_days": 2, "timezone": "Asia/Kolkata"})
    assert r.status_code == 200
    j = r.json()
    h = j["hourly"]
    assert len(h["time"]) == 48 and len(h["shortwave_radiation"]) == 48 and len(h["cloud_cover"]) == 48
    assert j["hourly_units"]["shortwave_radiation"] == "W/m²"
    assert max(h["shortwave_radiation"]) > 300 and min(h["shortwave_radiation"]) == 0   # day and night


def test_open_meteo_error_shape():
    r = c.get("/open-meteo/v1/forecast", params={"latitude": 200, "longitude": 86.1})
    assert r.status_code == 400 and r.json()["error"] is True and "reason" in r.json()


def test_electricitymaps_needs_token():
    assert c.get("/electricitymaps/v3/carbon-intensity/latest", params={"zone": "IN-EA"}).status_code == 401
    r = c.get("/electricitymaps/v3/carbon-intensity/latest", params={"zone": "IN-EA"}, headers={"auth-token": "mock-emaps-key"})
    j = r.json()
    assert r.status_code == 200 and j["zone"] == "IN-EA" and 300 < j["carbonIntensity"] < 1100 and "datetime" in j


def test_iex_prices_match_the_market_model():
    d = exchange_day(20_400)
    import datetime as dt
    date = (dt.date(1970, 1, 1) + dt.timedelta(days=20_400)).isoformat()
    r = c.get("/iex/api/v1/markets/DAM/prices", params={"date": date}, headers={"Authorization": "Bearer mock-iex-token"})
    j = r.json()
    assert r.status_code == 200 and len(j["blocks"]) == 96 and j["blocks"][0]["block"] == 1
    assert abs(j["blocks"][10]["mcpRsMWh"] / 1000 - d[10]["dam"]) < 0.01
    assert c.get("/iex/api/v1/markets/DAM/prices", params={"date": date}).status_code == 401
    assert c.get("/iex/api/v1/markets/XYZ/prices", params={"date": date}, headers={"Authorization": "Bearer mock-iex-token"}).status_code in (400, 404, 422)


def test_hes_registers_obis():
    r = c.get("/hes/api/v1/meters/incomer/registers", headers={"Authorization": "Bearer mock-hes-token"})
    j = r.json()
    assert r.status_code == 200
    obis = {x["obis"] for x in j["registers"]}
    assert "1.0.1.8.0.255" in obis   # +A import register, full OBIS code with group F


def test_cashfree_gstin_checksum_and_fields():
    good = gstin_with_checksum("20AAACV1234F1Z")
    assert gstin_checksum_ok(good)
    r = c.post("/cashfree/verification/gstin", json={"GSTIN": good}, headers=CF)
    j = r.json()
    assert r.status_code == 200 and j["valid"] is True and j["GSTIN"] == good
    for k in ("legal_name_of_business", "gst_in_status", "principal_place_address", "date_of_registration", "constitution_of_business"):
        assert k in j
    bad = good[:-1] + ("0" if good[-1] != "0" else "1")
    jb = c.post("/cashfree/verification/gstin", json={"GSTIN": bad}, headers=CF).json()
    assert not jb.get("valid")   # bad check digit → not a valid GSTIN
    e = c.post("/cashfree/verification/gstin", json={"GSTIN": good})
    assert e.status_code == 401 and {"type", "code", "message"} <= set(e.json())


def test_cashfree_udyam():
    r = c.post("/cashfree/verification/udyam", json={"verification_id": "t-1", "udyam": "UDYAM-JH-05-0012345"}, headers=CF)
    assert r.status_code == 200 and r.json()["status"] in ("SUCCESS", "UDYAM_NOT_FOUND", "UDYAM_IS_CANCELLED")
    dup = c.post("/cashfree/verification/udyam", json={"verification_id": "t-1", "udyam": "UDYAM-JH-05-0012345"}, headers=CF)
    assert dup.status_code == 409


def test_openadr_token_event_flow():
    base = "/openadr/openadr3/3.0.1"
    t = c.post(f"{base}/auth/token", data={"grant_type": "client_credentials", "client_id": "vbw-ven", "client_secret": "mock-ven-secret"})
    assert t.status_code == 200
    tok = t.json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    assert c.get(f"{base}/programs", headers=h).status_code == 200
    n0 = len(c.get(f"{base}/events", headers=h).json())
    p = c.post(f"{base}/events", json={"minutes": 45, "eventName": "test"}, headers={"Authorization": "Bearer mock-bl-token"})
    assert p.status_code in (200, 201)
    ev = c.get(f"{base}/events", headers=h).json()
    assert len(ev) == n0 + 1 and ev[-1]["intervals"]
    assert c.post(f"{base}/events", json={"minutes": 45}, headers=h).status_code in (401, 403)   # a VEN cannot create events


def test_nasa_power_geojson():
    r = c.get("/nasa-power/api/temporal/climatology/point", params={"parameters": "ALLSKY_SFC_SW_DWN", "community": "RE", "latitude": 22.8, "longitude": 86.1, "format": "JSON"})
    j = r.json()
    assert r.status_code == 200 and j["type"] == "Feature"
    p = j["properties"]["parameter"]["ALLSKY_SFC_SW_DWN"]
    assert {"JAN", "DEC", "ANN"} <= set(p) and 3 < p["ANN"] < 7


def test_fx_and_climatiq():
    f = c.get("/fx/latest", params={"base": "EUR", "symbols": "INR"}).json()
    assert f["base"] == "EUR" and 70 < f["rates"]["INR"] < 130
    r = c.post("/climatiq/data/v1/estimate", json={"emission_factor": {"activity_id": "metals-type_steel_section", "data_version": "^21"}, "parameters": {"weight": 1, "weight_unit": "t"}},
               headers={"Authorization": "Bearer mock-climatiq-key"})
    assert r.status_code == 200 and r.json()["co2e_unit"] == "kg" and r.json()["co2e"] > 0
    assert c.post("/climatiq/data/v1/estimate", json={}).status_code == 401


def test_whatsapp_send_and_media():
    h = {"Authorization": "Bearer mock-wa-token"}
    r = c.post("/whatsapp/v21.0/109876543210123/messages", json={"messaging_product": "whatsapp", "to": "919800000001", "type": "text", "text": {"body": "hi"}}, headers=h)
    assert r.status_code == 200 and r.json()["messages"][0]["id"].startswith("wamid.")
    assert c.post("/whatsapp/v21.0/109876543210123/messages", json={}, headers={}).status_code == 401


def test_whatsapp_webhook_is_signed(monkeypatch):
    sent = {}

    class _R:
        status_code = 200

    class FakeClient:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, content=None, headers=None, **kw):
            sent.update(url=url, body=content, headers=headers)
            return _R()
    import mockapis.hub.main as M
    monkeypatch.setattr(M.httpx, "AsyncClient", FakeClient)
    r = c.post("/_whatsapp/send", data={"from": "919800000001", "text": "DIESEL 40 CH-2291"})
    assert r.status_code == 200 and r.json()["delivered"] == 200, r.text
    good = "sha256=" + hmac.new(b"mock-wa-app-secret", sent["body"], hashlib.sha256).hexdigest()
    assert sent["headers"]["X-Hub-Signature-256"] == good
    msg = json.loads(sent["body"])["entry"][0]["changes"][0]["value"]["messages"][0]
    assert msg["type"] == "text" and msg["text"]["body"] == "DIESEL 40 CH-2291" and msg["from"] == "919800000001"


def test_chaos_outage_rate_limit_and_stats():
    c.patch("/_admin/api/providers/fx", json={"down": True})
    r = c.get("/fx/latest", params={"base": "EUR", "symbols": "INR"})
    assert r.status_code == 503
    c.patch("/_admin/api/providers/fx", json={"reset": True})
    assert c.get("/fx/latest", params={"base": "EUR", "symbols": "INR"}).status_code == 200
    n, _w = chaos.PROFILES["whatsapp"]["rl"] if hasattr(chaos, "PROFILES") else (80, 1)
    h = {"Authorization": "Bearer mock-wa-token"}
    codes = [c.post("/whatsapp/v21.0/109876543210123/messages", json={"messaging_product": "whatsapp", "to": "1", "type": "text", "text": {"body": "x"}}, headers=h).status_code for _ in range(n + 5)]
    assert 429 in codes
    st = {p["id"]: p for p in c.get("/_admin/api/providers").json()}
    assert st["whatsapp"]["rate_limited"] >= 1 and st["fx"]["requests"] >= 2


def test_second_wave_requires_auth_and_answers():
    import base64 as b64
    from mockapis.hub.extra import gtin_for
    B = lambda k: {"Authorization": f"Bearer {k}"}
    assert c.get("/solcast/rooftop_sites/x/forecasts").status_code == 401
    assert len(c.get("/solcast/rooftop_sites/x/forecasts", headers=B("mock-solcast-key")).json()["forecasts"]) == 96
    assert c.get("/watttime/login", headers={"Authorization": "Basic " + b64.b64encode(b"ck-demo:wrong").decode()}).status_code == 401
    assert c.post("/ewaybill/v1.03/auth", headers={"gspappid": "x", "gspappsecret": "y"}, json={"action": "ACCESSTOKEN", "username": "u"}).status_code == 401
    assert c.get("/ewaybill/v1.03/ewayapi/GetEwayBillsofOtherParty", params={"date": "01/12/2026"}, headers={"authtoken": "forged"}).status_code == 401
    assert c.get(f"/gs1/datakart/v1/products/{gtin_for('MC50')[:-1]}0", headers=B("mock-gs1-key")).status_code in (404, 422)
    r = c.post("/anthropic/v1/messages", headers={"x-api-key": "mock-claude-key"}, json={})
    assert r.status_code == 400 and r.json()["type"] == "error"   # anthropic-version header is required
    assert c.post("/aa/v2/Consent", headers={"client_api_key": "mock-aa-key"}, json={"ConsentDetail": {"Customer": {"id": "nobody"}}}).status_code == 400


def test_ewaybill_gstins_are_valid():
    import datetime as dt
    from mockapis.hub.extra import _ewbs
    for k in range(20):
        for b in _ewbs(dt.date(2026, 11, 1) + dt.timedelta(days=k), "20AAACV1234F1Z3"):
            assert gstin_checksum_ok(b["fromGstin"]) and len(b["fromGstin"]) == 15
