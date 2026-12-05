"""The product's API client against the dummy-API hub: real formats, auth, retries, circuit breaker, fallbacks,
WhatsApp capture (signed webhook → photo saved / entry posted → reply) and OpenADR demand response."""
import hashlib
import hmac
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

API = Path(__file__).resolve().parents[2]
PORT = 19099


@pytest.fixture(scope="module")
def hub():
    from mockapis.hub import chaos
    from mockapis.hub import main as M
    assert chaos.FAST, "tests run the hub without sleeping (MOCK_FAST=1)"
    server = uvicorn.Server(uvicorn.Config(M.app, host="127.0.0.1", port=PORT, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", PORT), 0.2).close()
            break
        except OSError:
            time.sleep(0.05)
    yield M
    server.should_exit = True
    th.join(5)


@pytest.fixture(scope="module")
def client(hub):
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=API, check=True, capture_output=True)
    from app.seed.run import seed, truncate_all
    truncate_all()
    seed()
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh(hub):
    from app.services import integrations as I
    for p in I.PROVIDERS.values():
        p.reset()
    I._cache.clear()
    for pid in hub.chaos.STATE:
        hub.chaos.STATE[pid]["down"] = False
        hub.chaos.STATE[pid]["error_rate"] = 0
    yield


def login(c, email):
    code = c.post("/api/v1/auth/otp/request", json={"email": email}).json()["devCode"]
    return {"Authorization": f"Bearer {c.post('/api/v1/auth/otp/verify', json={'email': email, 'code': code}).json()['token']}"}


def test_settings_default_to_the_mock_hub():
    from app.config import settings
    assert settings.iex_api_url == f"http://127.0.0.1:{PORT}/iex/api/v1" and settings.iex_api_key == "mock-iex-token"


def test_real_url_never_gets_a_mock_key():
    from app.config import Settings
    s = Settings(electricitymaps_url="https://api.electricitymap.org/v3", kyb_api_url="https://api.cashfree.com/verification")
    assert s.electricitymaps_api_key == "" and s.kyb_client_id == "" and s.kyb_client_secret == ""
    assert s.iex_api_key == "mock-iex-token"   # untouched providers stay on the mock


def test_every_provider_answers_through_the_client(client):
    from app.services import integrations as I
    from app.services import connectors  # noqa: F401  (registers the second wave)
    assert len(I.PROVIDERS) == 30
    for pid in I.PROVIDERS:
        res = I.probe(pid)
        assert res["ok"], (pid, res)
        assert res["stats"]["mode"] == "mock" and res["stats"]["calls"] >= 1


def test_exchange_prices_come_from_the_iex_api_and_match_the_model(client):
    from app.domain.grid import market_day
    from app.services import integrations as I
    day = I.IexAdapter().day(20_420)
    model = market_day(20_420, 0)
    assert day[0]["priceSource"] == "mock"
    assert all(abs(a["dam"] - b["dam"]) < 0.01 and abs(a["rtm"] - b["rtm"]) < 0.01 and abs(a["gdam"] - b["gdam"]) < 0.01 for a, b in zip(day, model))


def test_outage_falls_back_then_circuit_opens(client, hub):
    from app.services import integrations as I
    hub.chaos.STATE["fx"]["down"] = True
    for _ in range(3):
        I._cache.pop("fx", None)
        r = I.fx_inr_per_eur()
        assert r["source"] == "simulated" and r["inrPerEur"] is None   # fallback, no crash
    st = I.PROVIDERS["fx"].stats()
    assert st["state"] == "down" and "503" in (st["lastError"] or "")
    t0 = time.perf_counter()
    with pytest.raises(I.ProviderError, match="circuit open"):
        I.PROVIDERS["fx"].request("GET", "/latest")
    assert time.perf_counter() - t0 < 0.05   # fails fast while open


def test_last_good_value_survives_an_outage(client, hub):
    from app.services import integrations as I
    good = I.solar_potential(250)
    assert good["source"] == "mock" and good["expectedMwhPerYear"] > 300
    hub.chaos.STATE["nasa_power"]["down"] = True
    again = I.solar_potential(250)   # within TTL: served from cache, no call
    assert again["expectedMwhPerYear"] == good["expectedMwhPerYear"]


def test_retry_recovers_from_transient_5xx(client, hub):
    from app.services import integrations as I
    calls = {"n": 0}
    orig = hub.chaos.decide

    def flaky(pid, key):
        if pid == "climatiq":
            calls["n"] += 1
            if calls["n"] == 1:
                return ("5xx", 0)
        return orig(pid, key)
    hub.chaos.decide = flaky
    try:
        r = I.climatiq_estimate("metals-type_steel_section", {"weight": 1, "weight_unit": "t"})
    finally:
        hub.chaos.decide = orig
    assert calls["n"] >= 2 and r.get("co2e", 0) > 0


def test_sources_endpoint_reports_mode_and_stats(client):
    h = login(client, "priya@vardhan.example")
    assert client.post("/api/v1/integrations/iex/probe", headers=h).json()["ok"]
    src = {s["id"]: s for s in client.get("/api/v1/sources", headers=h).json()}
    assert src["iex"]["status"] == "mock" and src["iex"]["stats"]["p50"] is not None
    assert client.post("/api/v1/integrations/iex/probe", headers=login(client, "ramesh@vardhan.example")).status_code == 403


def _webhook(client, msg: dict, secret: str = "mock-wa-app-secret"):
    payload = {"object": "whatsapp_business_account", "entry": [{"id": "W", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp", "metadata": {"phone_number_id": "109876543210123"},
        "contacts": [{"profile": {"name": "Ramesh"}, "wa_id": msg["from"]}], "messages": [msg]}}]}]}
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/v1/integrations/whatsapp/webhook", content=raw, headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig})


def test_whatsapp_webhook_verification_and_signature(client):
    ok = client.get("/api/v1/integrations/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "carbonkhata-verify", "hub.challenge": "1234"})
    assert ok.status_code == 200 and ok.text == "1234"
    assert client.get("/api/v1/integrations/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"}).status_code == 403
    bad = _webhook(client, {"from": "919800000001", "id": "wamid.x", "type": "text", "text": {"body": "help"}}, secret="not-the-secret")
    assert bad.status_code == 401


def test_whatsapp_text_posts_entry_and_replies(client, hub):
    h = login(client, "priya@vardhan.example")
    n_out = sum(1 for m in hub.CHAT if m["dir"] == "out")
    assert _webhook(client, {"from": "919800000001", "id": "wamid.TEST1", "type": "text", "text": {"body": "DIESEL 40 WA-0001"}}).status_code == 200
    assert _webhook(client, {"from": "919800000001", "id": "wamid.TEST1", "type": "text", "text": {"body": "DIESEL 40 WA-0001"}}).status_code == 200   # Meta retries: once only
    ents = [e for e in client.get("/api/v1/ledger/entries?register=DIESEL", headers=h).json() if e.get("docRef") == "WA-0001"]
    assert len(ents) == 1 and ents[0]["qty"] == 40 and ents[0]["by"] == "Ramesh"
    replies = [m for m in hub.CHAT if m["dir"] == "out"][n_out:]
    assert replies and replies[0]["to"] == "919800000001" and ("Posted" in replies[0]["text"] or "Held" in replies[0]["text"])


def test_whatsapp_unknown_sender_is_refused(client, hub):
    _webhook(client, {"from": "919999999999", "id": "wamid.U", "type": "text", "text": {"body": "DIESEL 5"}})
    assert "not registered" in [m for m in hub.CHAT if m["dir"] == "out"][-1]["text"]


def test_whatsapp_photo_is_saved_on_this_machine(client, hub, tmp_path):
    jpg = b"\xff\xd8\xff\xe0" + b"0" * 2000 + b"\xff\xd9"
    p = tmp_path / "slip.jpg"
    p.write_bytes(jpg)
    hub.MEDIA["1234567890123456"] = {"path": str(p), "mime": "image/jpeg", "sha256": "x", "size": len(jpg), "url_tokens": {}}
    assert _webhook(client, {"from": "919800000001", "id": "wamid.IMG1", "type": "image",
                             "image": {"caption": "CH-7788", "mime_type": "image/jpeg", "sha256": "x", "id": "1234567890123456"}}).status_code == 200
    h = login(client, "priya@vardhan.example")
    docs = client.get("/api/v1/documents", headers=h).json()
    d = next(x for x in docs if x.get("docRef") == "CH-7788")
    assert d["by"] == "Ramesh" and d["image"]
    assert client.get(d["url"], headers=h).content == jpg   # the exact bytes, saved under captures/<date>/ on this machine
    assert "Photo saved" in [m for m in hub.CHAT if m["dir"] == "out"][-1]["text"]


def test_openadr_event_reaches_the_ems(client, hub):
    from app.live import registry
    from app.services import integrations as I
    from app.services.jobs import _openadr
    tw = registry.get_twin("vbw")
    assert tw is not None
    I.openadr_poll()   # mark whatever is already on the VTN as seen
    n0 = tw.ems.dr_events
    tok = "mock-bl-token"
    import httpx
    r = httpx.post(f"http://127.0.0.1:{PORT}/openadr/openadr3/3.0.1/events", json={"minutes": 45, "eventName": "Test peak"}, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 201
    _openadr()
    assert tw.ems.dr_events == n0 + 1 and tw.ems.stress_event_until > tw.clock
    _openadr()   # the same event is not applied twice
    assert tw.ems.dr_events == n0 + 1


def test_ewaybills_post_steel_receipts_once(client, hub):
    import datetime as dt
    h = login(client, "priya@vardhan.example")
    # find a day with inbound bills
    for back in range(7):
        d = (dt.date.today() - dt.timedelta(days=back)).isoformat()
        bills = client.get(f"/api/v1/connected/ewaybills?date={d}", headers=h).json()["bills"]
        if bills:
            break
    assert bills, "the dummy GSP returns inbound bills on most days"
    a = client.post("/api/v1/connected/ewaybills/import", headers=h, json={"date": d}).json()
    assert a["posted"] + a["held"] + a["alreadyImported"] == len(bills)
    b = client.post("/api/v1/connected/ewaybills/import", headers=h, json={"date": d}).json()
    assert b["posted"] == 0 and b["alreadyImported"] == len(bills)   # one bill posts once
    ents = [e for e in client.get("/api/v1/ledger/entries?register=HR_SHEET", headers=h).json() if (e.get("docRef") or "").startswith("EWB ")]
    assert {e["docRef"] for e in ents} >= {f"EWB {x['ewbNo']}" for x in bills}
    assert all(x["imported"] for x in client.get(f"/api/v1/connected/ewaybills?date={d}", headers=h).json()["bills"])


def test_whatsapp_voice_note_goes_through_bhashini(client, hub, tmp_path):
    from mockapis.hub import extra
    audio = b"OggS" + b"v" * 900
    p = tmp_path / "v.ogg"
    p.write_bytes(audio)
    extra.TRANSCRIPTS[hashlib.sha256(audio).hexdigest()] = "डीज़ल चालीस लीटर स्लिप सी एच सात सात एक"
    hub.MEDIA["2234567890123456"] = {"path": str(p), "mime": "audio/ogg", "sha256": "x", "size": len(audio), "url_tokens": {}}
    assert _webhook(client, {"from": "919800000001", "id": "wamid.VOICE1", "type": "audio", "audio": {"id": "2234567890123456", "mime_type": "audio/ogg"}}).status_code == 200
    out = [m["text"] for m in hub.CHAT if m["dir"] == "out"][-2:]
    assert "Heard" in out[0] and "DIESEL 40 CH-771" in out[0] and ("Posted" in out[1] or "Held" in out[1])


def test_voice_note_upload_parses_entry(client):
    h = login(client, "ramesh@vardhan.example")
    r = client.post("/api/v1/connected/voice-note", headers=h, files={"file": ("n.ogg", b"OggS-unknown-clip", "audio/ogg")}, data={"post": "false"}).json()
    assert r["hindi"] and r["parsed"] and r["parsed"]["qty"] > 0 and "ledger" not in r


def test_green_loan_consent_to_offers(client):
    h = login(client, "owner@vardhan.example")
    r = client.post("/api/v1/connected/green-loan", headers=h, json={"amount": 2500000})
    j = r.json()
    assert r.status_code == 200 and j["consent"] == "READY" and j["bank"]["months"] == 12 and len(j["offers"]) == 3
    assert client.post("/api/v1/connected/green-loan", headers=login(client, "ramesh@vardhan.example"), json={"amount": 2500000}).status_code == 403


def test_connected_reads_and_failure_is_clear(client, hub):
    h = login(client, "priya@vardhan.example")
    for path in ("solar-forecast", "marginal-emissions", "weather-warnings", "grid-mix", "exchanges", "credit-prices", "machines", "gateway", "meter-crosscheck", "products"):
        assert client.get(f"/api/v1/connected/{path}", headers=h).status_code == 200, path
    assert client.post("/api/v1/connected/freight", headers=h, json={"vehicle": "JH05AX1234", "weightT": 4, "km": 80}).json()["kgCo2e"] > 0
    assert client.get("/api/v1/connected/company?cin=U28999JH2009PTC012345", headers=h).json()["company_status"] == "Active"
    cert = client.post("/api/v1/connected/certificate", headers=h, files={"file": ("mtc.pdf", b"%PDF-1.4 mtc", "application/pdf")}).json()
    assert "heat_number" in cert["fields"]
    meter = client.post("/api/v1/connected/meter-photo", headers=h, files={"file": ("m.jpg", b"\xff\xd8meter", "image/jpeg")}).json()
    assert meter["reading"] > 0 and meter["unit"] == "kWh"
    assert client.get("/api/v1/connected/lab-results?lot=WF-2604", headers=h).json()["tests"]
    hub.chaos.STATE["opcua"]["down"] = True
    r = client.get("/api/v1/connected/machines", headers=h)
    assert r.status_code == 502 and "Provider unavailable" in r.json()["detail"]


def test_romanised_hindi_voice_note_is_understood():
    """A voice note typed without a Hindi keyboard ("LPG unnees kilo") still parses to LPG 19."""
    from mockapis.hub import extra
    from app.services import connectors as C
    assert C.parse_spoken(extra._hi_to_en("LPG unnees kilo"))["qty"] == 19
    assert C.parse_spoken(extra._hi_to_en("Dizel chalees litar"))["registerId"] == "DIESEL"
