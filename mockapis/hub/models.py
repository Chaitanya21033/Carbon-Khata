"""Deterministic dummy data behind the mocks (all invented, shaped like the real services)."""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from demo_data.rng import rng  # noqa: E402

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def tf(x: float, d: int) -> float:
    return float(Decimal(x).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP))


def h01(*parts) -> float:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


# ---------------- exchange (same price process as the CarbonKhata market model, so results stay comparable) ----------------
def _interp(pts, h):
    for i in range(len(pts) - 1):
        h0, v0 = pts[i]; h1, v1 = pts[i + 1]
        if h0 <= h <= h1:
            t = (h - h0) / (h1 - h0)
            return v0 + (v1 - v0) * (0.5 - 0.5 * math.cos(math.pi * t))
    return pts[-1][1]


PRICE = [(0, 4.6), (4, 3.9), (6.5, 5.2), (8.5, 5.8), (10, 3.4), (12.5, 2.4), (15, 3.0), (17, 6.2), (18.5, 9.4), (21, 9.6), (22.5, 7.2), (24, 4.6)]
DEMAND = [(0, 34), (4, 31), (7, 37), (10, 41), (13, 42), (16, 41), (18, 43), (20, 46), (22, 42), (24, 34)]
CAP = 10.0


def exchange_day(day_index: int) -> list[dict]:
    """₹/kWh for DAM, G-DAM, RTM per 15-min block (identical draws to CarbonKhata's market_day)."""
    r = rng(9001 + day_index * 31)
    day_cloud = 0.15 * r.next()
    out = []
    for b in range(96):
        h = b / 4
        sun = max(0.0, math.sin((math.pi * (h - 6.2)) / 12.6))
        demand = _interp(DEMAND, h) * (1 + r.normal(0.008))
        dam = min(CAP, max(1.6, _interp(PRICE, h) + r.normal(0.25)))
        rtm = min(CAP, max(1.2, dam + r.normal(0.6) + (2.5 if r.next() < 0.03 else 0)))
        gdam = min(CAP, dam + (-0.2 if sun > 0.3 else 0.9))
        out.append({"dam": tf(dam, 2), "gdam": tf(gdam, 2), "rtm": tf(rtm, 2), "demand": demand, "solar": 22 * sun * (1 - day_cloud)})
    return out


# ---------------- weather / solar ----------------
def sun_at(hour_local: float) -> float:
    return max(0.0, math.sin((math.pi * (hour_local - 6.2)) / 12.6))


def cloud_at(day: dt.date, hour: int, lat: float, lon: float) -> float:
    base = 25 + 30 * h01("cloud", day.isoformat(), round(lat, 1), round(lon, 1))
    return max(0.0, min(100.0, base + 25 * math.sin((hour + 3 * h01("ph", day.isoformat())) / 3.5)))


# NASA POWER-like climatology (kWh/m²/day) for eastern India (Jamshedpur ≈ 22.8°N); shifted mildly by latitude
CLIMATOLOGY = {"JAN": 4.42, "FEB": 5.18, "MAR": 5.92, "APR": 6.31, "MAY": 6.18, "JUN": 4.62, "JUL": 3.93, "AUG": 3.88, "SEP": 4.02, "OCT": 4.51, "NOV": 4.38, "DEC": 4.09}


def climatology(lat: float) -> dict:
    k = 1 + (22.8 - abs(lat)) * 0.004
    vals = {m: round(v * k, 2) for m, v in CLIMATOLOGY.items()}
    days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    vals["ANN"] = round(sum(v * d for v, d in zip(vals.values(), days)) / 365, 2)
    return vals


# ---------------- grid carbon (Electricity Maps-like, gCO2eq/kWh, lifecycle) ----------------
ZONES = {"IN-EA": 760, "IN-NO": 690, "IN-SO": 610, "IN-WE": 700, "IN-NE": 360}


def carbon_intensity(zone: str, t: dt.datetime) -> int:
    h = t.astimezone(IST).hour + t.astimezone(IST).minute / 60
    base = ZONES[zone]
    return round(base - 110 * sun_at(h) + (40 if 18 <= h < 22 else 0) + 12 * math.sin(t.timestamp() / 9000))


# ---------------- GSTIN (real checksum) ----------------
CP = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum_ok(g: str) -> bool:
    total = 0
    for i, ch in enumerate(g[:14]):
        v = CP.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return CP[(36 - total % 36) % 36] == g[14]


def gstin_with_checksum(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        v = CP.index(ch) * (2 if i % 2 else 1)
        total += v // 36 + v % 36
    return first14 + CP[(36 - total % 36) % 36]


STATES = {"20": ("Jharkhand", "Jamshedpur", "831013"), "21": ("Odisha", "Cuttack", "753001"), "27": ("Maharashtra", "Pune", "411018"), "29": ("Karnataka", "Bengaluru", "560058"),
          "06": ("Haryana", "Faridabad", "121003"), "09": ("Uttar Pradesh", "Lucknow", "226010"), "24": ("Gujarat", "Rajkot", "360003"), "33": ("Tamil Nadu", "Chennai", "600058"),
          "19": ("West Bengal", "Kolkata", "700001"), "07": ("Delhi", "New Delhi", "110020")}
NAMES = ["Shakti Pressings", "Kiran Fabricators", "Annapurna Snacks", "Dalma Forgings", "Coatwell Finishers", "Precision Tool Room", "Subarnarekha Castings", "Green Metal Recyclers"]
FORMS = ["Private Limited Company", "Partnership", "Proprietorship", "Limited Liability Partnership"]
