"""WhatsApp capture: the operator sends a photo or a short text to the plant's WhatsApp number.

Meta (or the mock hub) POSTs a signed webhook here. We verify X-Hub-Signature-256, map the sender's number to a
CarbonKhata user, then:
  * image  → download via the Graph media API, save under captures/<date>/, show on the dashboard
  * text   → "DIESEL 40 CH-2291" posts a ledger entry with the same checks as the app (held if suspicious)
and reply on WhatsApp. Processing runs after the 200 reply, as Meta expects a fast acknowledgement.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from ..config import settings
from ..db import session_scope
from ..models import RoleAssignment, Tenant, User
from ..security import Ctx
from ..services import integrations

r = APIRouter(prefix="/api/v1/integrations/whatsapp", tags=["whatsapp"])
log = logging.getLogger("carbonkhata.whatsapp")
HELP = ("Send a register entry as: REGISTER QTY [SLIP], or say it in Hindi in a voice note\n"
        "e.g. DIESEL 40 CH-2291 · LPG 19 · CO2_GAS 30 · HR_SHEET 3200 · PAINT 22\n"
        "Or send a photo of a slip / meter. The caption becomes the slip number.")
ALIASES = {"CO2": "CO2_GAS", "STEEL": "HR_SHEET", "HR": "HR_SHEET", "OIL": "HYD_OIL", "SCRAP": "SCRAP_HR"}


@r.get("/webhook", response_class=PlainTextResponse)
def verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"), challenge: str = Query("", alias="hub.challenge")):
    """Meta's one-time subscription check."""
    if mode == "subscribe" and hmac.compare_digest(token, settings.whatsapp_verify_token):
        return challenge
    raise HTTPException(403, "Verification failed")


@r.post("/webhook")
async def receive(request: Request, bg: BackgroundTasks):
    raw = await request.body()
    sig = request.headers.get("X-Hub-Signature-256", "")
    good = "sha256=" + hmac.new(settings.whatsapp_app_secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, good):
        raise HTTPException(401, "Bad signature")
    payload = json.loads(raw)
    for entry in payload.get("entry", []):
        for ch in entry.get("changes", []):
            v = ch.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in v.get("contacts", [])}
            for m in v.get("messages", []):
                bg.add_task(handle, m, names.get(m.get("from")))
    return {"ok": True}


def _ctx_for(phone: str) -> Ctx | None:
    mapping = dict(p.split(":", 1) for p in settings.whatsapp_senders.split(",") if ":" in p)
    email = mapping.get(phone)
    if not email:
        return None
    with session_scope() as db:
        u = db.scalars(select(User).where(User.email == email)).first()
        ra = db.scalars(select(RoleAssignment).where(RoleAssignment.user_id == u.id)).first() if u else None
        t = db.get(Tenant, ra.tenant_id) if ra else None
        if not (u and ra and t):
            return None
        return Ctx(user_id=u.id, name=u.name, email=u.email, role=ra.role, tenant_id=t.id, tenant_kind=t.kind, tenant_code=t.code)


def handle(m: dict, profile_name: str | None):
    phone = m.get("from", "")
    ctx = _ctx_for(phone)
    if ctx is None:
        integrations.whatsapp_send(phone, "This number is not registered with CarbonKhata. Ask your plant's ESG custodian to add it.")
        return
    try:
        if m.get("type") == "image":
            _image(ctx, phone, m)
        elif m.get("type") == "text":
            _text(ctx, phone, m)
        elif m.get("type") == "audio":
            _voice(ctx, phone, m)
        else:
            integrations.whatsapp_send(phone, "Only photos, voice notes and text entries are supported.\n" + HELP)
    except Exception as e:  # never let one message kill the worker
        log.exception("WhatsApp message failed")
        integrations.whatsapp_send(phone, f"Sorry, that did not go through ({type(e).__name__}). Please try again.")


def _image(ctx: Ctx, phone: str, m: dict):
    from .core import store_document
    img = m.get("image", {})
    data, mime = integrations.whatsapp_media(img["id"])
    caption = (img.get("caption") or "").strip()
    slip = caption if re.fullmatch(r"[A-Za-z0-9/_-]{3,30}", caption) else ""
    with session_scope() as db:
        try:
            d = store_document(db, ctx, "slip" if slip else "site", "" if slip else caption, slip, f"whatsapp_{img['id']}.jpg", mime, data, via="whatsapp")
            integrations.whatsapp_send(phone, f"✅ Photo saved ({d['kindLabel']}{' ' + slip if slip else ''}). It is on the plant dashboard now.")
        except HTTPException as e:
            integrations.whatsapp_send(phone, f"Not saved: {e.detail}")


def _text(ctx: Ctx, phone: str, m: dict):
    from ..live.registry import _held_item, get_twin, push_snapshot
    from ..live.twin import device_for
    from ..services import ledger as svc
    body = (m.get("text", {}).get("body") or "").strip()
    if body.lower() in ("help", "hi", "hello", "?"):
        integrations.whatsapp_send(phone, HELP)
        return
    mm = re.fullmatch(r"([A-Za-z_0-9]+)\s+(\d+(?:\.\d+)?)(?:\s+(\S+))?", body)
    if not mm:
        integrations.whatsapp_send(phone, "I could not read that.\n" + HELP)
        return
    reg = ALIASES.get(mm.group(1).upper(), mm.group(1).upper())
    req = {"registerId": reg, "line": "issued", "qty": float(mm.group(2)), "docRef": mm.group(3), "source": "app", "idempotencyKey": f"wa-{m.get('id')}",
           "by": ctx.name, "reason": "WhatsApp entry", "_device": device_for(reg)}
    with session_scope() as db:
        try:
            res = svc.post(db, ctx, ctx.tenant_id, req)
        except HTTPException as e:
            integrations.whatsapp_send(phone, f"Not posted: {e.detail}")
            return
    tw = get_twin(ctx.tenant_id)
    if tw and res["result"] in ("posted", "held"):
        tw.entry_result(req, res["result"], (res.get("hold") or {}).get("rule"), (res.get("hold") or {}).get("reason"), _held_item(res, req))
        push_snapshot(tw, True)
    if res["result"] == "held":
        integrations.whatsapp_send(phone, f"⚠️ Held for review ({res['hold']['rule']}): {res['hold']['reason']}")
    elif res["result"] == "duplicate":
        integrations.whatsapp_send(phone, "Already received.")
    else:
        integrations.whatsapp_send(phone, f"✅ Posted: {reg} {mm.group(2)}{' · slip ' + mm.group(3) if mm.group(3) else ''}.")


def _voice(ctx: Ctx, phone: str, m: dict):
    """Voice note in Hindi → Bhashini (speech to text, then English) → the same entry path as a typed message."""
    from ..services import connectors as C
    from ..services.integrations import ProviderError
    try:
        data, _mime = integrations.whatsapp_media(m["audio"]["id"])
        t = C.bhashini_transcribe(data, "ogg")
    except ProviderError as e:
        integrations.whatsapp_send(phone, f"Could not transcribe the voice note ({e}). Please type the entry instead.")
        return
    p = C.parse_spoken(t["english"])
    if not p:
        integrations.whatsapp_send(phone, f"Heard: “{t['hindi']}” ({t['english']}), but could not find a register and quantity.\n" + HELP)
        return
    body = f"{p['registerId']} {p['qty']:g}" + (f" {p['docRef']}" if p["docRef"] else "")
    integrations.whatsapp_send(phone, f"🎤 Heard: “{t['hindi']}” → {body}")
    _text(ctx, phone, {**m, "type": "text", "text": {"body": body}})
