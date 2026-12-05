"""Connected services: the product features built on the second wave of external APIs.

Every route calls its provider through the resilient client (services/connectors.py). A provider failure returns
502 with the reason, and nothing is written; ledger postings keep the usual checks (idempotency, holds).
"""
from __future__ import annotations

import datetime as dt
import hashlib
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import LedgerEntry, Tenant
from ..security import Ctx, current, require
from ..services import connectors as C
from ..services.integrations import ProviderError

r = APIRouter(prefix="/api/v1/connected", tags=["connected services"])
VIEW = ("operator", "custodian", "owner", "admin")
RW = ("operator", "custodian", "owner")
FIN = ("owner", "custodian", "admin")


def _call(fn, *a, **k):
    try:
        return fn(*a, **k)
    except ProviderError as e:
        raise HTTPException(502, f"Provider unavailable: {e}. Nothing was changed; try again or use the manual path.")


def _plant(db: Session, ctx: Ctx) -> Tenant:
    tid = ctx.tenant_id if ctx.role != "admin" else "vbw"
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Plant not found")
    return t


def post_entry(ctx: Ctx, tenant_id: str, req: dict, label: str) -> dict:
    """Post through the ledger service with the same checks as the app, then show it on the live dashboard."""
    from ..db import session_scope
    from ..live.registry import _held_item, get_twin, push_snapshot
    from ..live.twin import device_for
    from ..services import ledger as svc
    req = {"line": "received", "source": "app", **req, "_device": device_for(req["registerId"])}
    with session_scope() as db:
        res = svc.post(db, ctx, tenant_id, req)
    tw = get_twin(tenant_id)
    if tw and res["result"] in ("posted", "held"):
        tw.entry_result(req, res["result"], (res.get("hold") or {}).get("rule"), (res.get("hold") or {}).get("reason"), _held_item(res, req))
        tw.log("flow", label)
        push_snapshot(tw, True)
    return res


# ---------------------------------------------------------------- energy & grid signals
@r.get("/solar-forecast")
def solar_forecast(ctx: Ctx = Depends(require(*VIEW))):
    """Solcast P10/P50/P90 for the next 24 h, next to the Open-Meteo estimate the EMS uses."""
    return C.solcast_forecast()


@r.get("/marginal-emissions")
def marginal(ctx: Ctx = Depends(require(*VIEW))):
    """WattTime marginal-emissions percentile now, and the cleanest / dirtiest hours ahead."""
    return C.watttime_signal()


@r.get("/weather-warnings")
def warnings(ctx: Ctx = Depends(require(*VIEW))):
    """IMD district warnings (heat wave, thunderstorm) for the plant's district, 5 days."""
    return C.imd_warnings()


@r.get("/grid-mix")
def grid_mix(state: str = "Jharkhand", ctx: Ctx = Depends(require(*VIEW))):
    """CEA installed capacity by source for the state."""
    return C.cea_capacity(state)


@r.get("/exchanges")
def exchanges(date: Optional[str] = None, ctx: Ctx = Depends(require(*VIEW))):
    """Day-ahead average price on IEX, PXIL and HPX."""
    return C.pxil_compare(date)


@r.get("/credit-prices")
def credit_prices(ctx: Ctx = Depends(require(*VIEW))):
    """Carbonmark: median prices of comparable Indian credits, to value the plant's vintages."""
    return C.credit_prices()


# ---------------------------------------------------------------- plant data
@r.get("/meter-crosscheck")
def meter_crosscheck(ctx: Ctx = Depends(require(*VIEW))):
    """Schneider EcoStruxure (PowerLogic PM8000 on the incomer) vs the DISCOM smart meter."""
    return _call(C.ecostruxure_crosscheck)


@r.get("/machines")
def machines(ctx: Ctx = Depends(require(*VIEW))):
    """Machine states read from the plant's OPC UA server."""
    return _call(C.opcua_states)


@r.get("/gateway")
def gateway(ctx: Ctx = Depends(require(*VIEW))):
    """The site gateway's device shadow in AWS IoT Core."""
    return _call(C.gateway_shadow)


@r.post("/meter-photo")
async def meter_photo(file: UploadFile = File(...), ctx: Ctx = Depends(require(*RW))):
    """Claude vision reads the kWh register from a meter photo (for plants without a smart meter). Returns a suggestion; nothing is posted."""
    data = await file.read()
    if not data or len(data) > 10 * 1024 * 1024:
        raise HTTPException(422, "Send one photo under 10 MB")
    return _call(C.claude_meter_read, data, file.content_type or "image/jpeg")


# ---------------------------------------------------------------- capture
@r.post("/voice-note")
async def voice_note(file: UploadFile = File(...), post: bool = Form(False), ctx: Ctx = Depends(require(*RW))):
    """Hindi voice note → Bhashini (speech to text + translation) → register entry. With post=true the entry is posted."""
    data = await file.read()
    if not data:
        raise HTTPException(422, "Empty audio")
    t = _call(C.bhashini_transcribe, data, (file.filename or "a.ogg").rsplit(".", 1)[-1])
    parsed = C.parse_spoken(t["english"])
    out = {**t, "parsed": parsed}
    if post and parsed:
        req = {"registerId": parsed["registerId"], "line": "issued", "qty": parsed["qty"], "docRef": parsed["docRef"], "by": ctx.name, "reason": "Voice note (Bhashini)",
               "idempotencyKey": f"voice-{hashlib.sha256(data).hexdigest()[:24]}"}
        out["ledger"] = post_entry(ctx, ctx.tenant_id, req, f"Voice note → {parsed['registerId']} {parsed['qty']:g}")
    return out


@r.post("/certificate")
async def certificate(file: UploadFile = File(...), ctx: Ctx = Depends(require(*RW))):
    """Document AI reads a mill test certificate: supplier, heat number, grade, weight, chemistry. Low-confidence fields are flagged for review."""
    data = await file.read()
    if not data:
        raise HTTPException(422, "Empty file")
    return _call(C.docai_parse, data, file.content_type or "application/pdf")


def _ewb_state(db: Session, tenant_id: str, bills: list[dict]) -> list[dict]:
    keys = {f"ewb-{b['ewbNo']}" for b in bills}
    have = set(db.scalars(select(LedgerEntry.idempotency_key).where(LedgerEntry.tenant_id == tenant_id, LedgerEntry.idempotency_key.in_(keys))).all()) if keys else set()
    out = []
    for b in bills:
        it = b["itemList"][0]
        out.append({"ewbNo": b["ewbNo"], "date": b["ewayBillDate"], "supplier": b["fromTrdName"], "supplierGstin": b["fromGstin"], "docNo": b["docNo"], "item": it["productDesc"],
                    "hsn": it["hsnCode"], "qtyT": it["quantity"], "valueInr": b["totalValue"], "vehicle": b["vehicleNo"], "km": int(b["transDistance"]),
                    "imported": f"ewb-{b['ewbNo']}" in have})
    return out


@r.get("/ewaybills")
def ewaybills(date: Optional[str] = None, ctx: Ctx = Depends(require(*VIEW)), db: Session = Depends(get_db)):
    """Inbound e-way bills raised by suppliers against this plant's GSTIN (from the GST e-way bill system via a GSP)."""
    t = _plant(db, ctx)
    d = dt.date.fromisoformat(date) if date else dt.date.today()
    res = _call(C.ewaybills_for, d, t.gstin or "")
    return {**res, "gstin": t.gstin, "bills": _ewb_state(db, t.id, res["bills"])}


def import_ewaybills(ctx: Ctx, tenant_id: str, gstin: str, d: dt.date) -> dict:
    """Post each HR-steel e-way bill as a receipt (kg). The e-way bill number is the idempotency key, so a bill posts once."""
    res = C.ewaybills_for(d, gstin)
    posted, held, dup = 0, 0, 0
    for b in res["bills"]:
        it = b["itemList"][0]
        if str(it["hsnCode"]).startswith("7208") or "STEEL" in it["productName"].upper():
            req = {"registerId": "HR_SHEET", "line": "received", "qty": round(float(it["quantity"]) * 1000), "docRef": f"EWB {b['ewbNo']}", "by": "E-way bill (GSP)",
                   "reason": f"{b['fromTrdName']} · {b['docNo']} · {b['vehicleNo']}", "idempotencyKey": f"ewb-{b['ewbNo']}"}
            out = post_entry(ctx, tenant_id, req, f"E-way bill {b['ewbNo']}: {it['quantity']} t HR sheet received from {b['fromTrdName'].title()}")
            posted += out["result"] == "posted"
            held += out["result"] == "held"
            dup += out["result"] == "duplicate"
    return {"date": d.isoformat(), "bills": len(res["bills"]), "posted": posted, "held": held, "alreadyImported": dup, "source": res["source"]}


class ImportIn(BaseModel):
    date: Optional[str] = None


@r.post("/ewaybills/import")
def ewaybills_import(body: ImportIn, ctx: Ctx = Depends(require("custodian", "owner")), db: Session = Depends(get_db)):
    t = _plant(db, ctx)
    d = dt.date.fromisoformat(body.date) if body.date else dt.date.today()
    return _call(import_ewaybills, ctx, t.id, t.gstin or "", d)


# ---------------------------------------------------------------- logistics, identity
class FreightIn(BaseModel):
    vehicle: str
    weightT: float
    km: float


@r.post("/freight")
def freight(body: FreightIn, ctx: Ctx = Depends(require(*VIEW))):
    """Dispatch trip carbon: ULIP (VAHAN) for the truck, Carbon Interface for kg CO₂ from weight × distance."""
    if not (0 < body.weightT <= 60 and 0 < body.km <= 3000):
        raise HTTPException(422, "Weight 0–60 t and distance 0–3000 km")
    return _call(C.freight_estimate, body.vehicle, body.weightT, body.km)


@r.get("/company")
def company(cin: str, ctx: Ctx = Depends(current)):
    """Company master data (MCA, via a provider): status, incorporation, directors."""
    return _call(C.mca_company, cin)


# ---------------------------------------------------------------- finance
class LoanIn(BaseModel):
    amount: float = 2_500_000


@r.post("/green-loan")
def green_loan(body: LoanIn, ctx: Ctx = Depends(require(*FIN)), db: Session = Depends(get_db)):
    """Account Aggregator consent → 12 months of bank summary → OCEN loan offers priced on the plant's verified EMS saving."""
    from ..live.registry import get_twin
    t = _plant(db, ctx)
    tw = get_twin(t.id)
    sp = None
    if tw and tw.ems.naive.get("costInr"):
        sp = round((1 - tw.ems.today["costInr"] / tw.ems.naive["costInr"]) * 100, 1)
    if not (100_000 <= body.amount <= 50_000_000):
        raise HTTPException(422, "Amount ₹1 lakh – ₹5 crore")
    return _call(C.green_loan, body.amount, sp)


# ---------------------------------------------------------------- FMCG
@r.get("/lab-results")
def lab_results(lot: str, ctx: Ctx = Depends(require(*VIEW))):
    """Test results for a material lot from the QC lab's LIMS."""
    return _call(C.lims_results, lot)


@r.get("/products")
def products(ctx: Ctx = Depends(current)):
    """GS1 India DataKart records for the co-packer's SKUs, with the GS1 Digital Link for the pack QR."""
    out = []
    for sku, gtin in C.SKU_GTIN.items():
        try:
            out.append({"sku": sku, **C.gs1_product(gtin)})
        except ProviderError as e:
            out.append({"sku": sku, "gtin": gtin, "error": str(e)})
    return out
