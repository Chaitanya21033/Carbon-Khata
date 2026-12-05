"""Latency, jitter, errors, rate limits, outages and per-provider stats, applied to every mocked request."""
from __future__ import annotations

import math
import os
import random
import threading
import time
from collections import deque

from .profiles import PROFILES

FAST = os.environ.get("MOCK_FAST") == "1"   # tests: no sleeping, no random failures
_lock = threading.Lock()
STATE: dict[str, dict] = {}
LOG: deque = deque(maxlen=300)
_rl: dict[tuple, deque] = {}


def _init():
    for pid, p in PROFILES.items():
        STATE[pid] = {"down": False, "slow": 1.0, "error_rate": p["err5xx"], "timeout_rate": p["timeout"], "p50": p["p50"], "p95": p["p95"],
                      "requests": 0, "errors": 0, "rate_limited": 0, "lat": deque(maxlen=500), "maintenance": None}


_init()


def sample_latency_ms(pid: str) -> float:
    """Lognormal fitted to p50 / p95 (σ = ln(p95/p50) / 1.645): realistic long tail, i.e. jitter."""
    s = STATE[pid]
    mu = math.log(s["p50"])
    sigma = max(0.01, math.log(max(s["p95"], s["p50"] + 1) / s["p50"]) / 1.645)
    return random.lognormvariate(mu, sigma) * s["slow"]


def rate_limited(pid: str, key: str) -> float | None:
    n, window = PROFILES[pid]["rl"]
    now = time.monotonic()
    with _lock:
        q = _rl.setdefault((pid, key), deque())
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= n:
            return window - (now - q[0])
        q.append(now)
    return None


def decide(pid: str, key: str) -> tuple[str, float]:
    """Returns (outcome, delay_seconds). outcome: ok | down | 5xx | timeout | 429."""
    s = STATE[pid]
    with _lock:
        s["requests"] += 1
    if s["down"] or (s["maintenance"] and s["maintenance"][0] <= time.time() <= s["maintenance"][1]):
        return "down", 0 if FAST else 0.05
    wait = rate_limited(pid, key)
    if wait is not None:
        with _lock:
            s["rate_limited"] += 1
        return "429", wait
    if FAST:
        return "ok", 0
    r = random.random()
    if r < s["timeout_rate"]:
        return "timeout", 30.0
    if r < s["timeout_rate"] + s["error_rate"]:
        return "5xx", sample_latency_ms(pid) / 1000
    return "ok", sample_latency_ms(pid) / 1000


def record(pid: str, path: str, status: int, ms: float):
    s = STATE[pid]
    with _lock:
        s["lat"].append(ms)
        if status >= 400:
            s["errors"] += 1
        LOG.appendleft({"t": time.time(), "provider": pid, "path": path, "status": status, "ms": round(ms)})


def stats(pid: str) -> dict:
    s = STATE[pid]
    lat = sorted(s["lat"])
    q = lambda p: round(lat[min(len(lat) - 1, int(p * len(lat)))]) if lat else None
    seq = list(s["lat"])  # chronological: jitter = mean |difference| between consecutive latencies (RFC 3550 style)
    jitter = round(sum(abs(a - b) for a, b in zip(seq, seq[1:])) / (len(seq) - 1)) if len(seq) > 2 else None
    return {"id": pid, "name": PROFILES[pid]["name"], "real": PROFILES[pid]["real"], "format": PROFILES[pid]["fmt"], "down": s["down"], "slow": s["slow"],
            "error_rate": s["error_rate"], "timeout_rate": s["timeout_rate"], "profile_p50": s["p50"], "profile_p95": s["p95"], "rate_limit": PROFILES[pid]["rl"],
            "requests": s["requests"], "errors": s["errors"], "rate_limited": s["rate_limited"], "observed_p50": q(0.5), "observed_p95": q(0.95), "observed_p99": q(0.99),
            "jitter_ms": jitter, "maintenance": s["maintenance"]}
