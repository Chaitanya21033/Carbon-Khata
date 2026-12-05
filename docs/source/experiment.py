"""Measured with the real client against the running dummy hub: latency, jitter, an injected outage, the circuit breaker."""
import json, sys, time, httpx
sys.path.insert(0, "/home/user/Carbon-Khata/api")
import os
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://x:x@localhost/x_test")
from app.services import integrations as I
P = I.PROVIDERS["weather"]
P.reset()
rows = []
t0 = time.time()
down_set = up_set = False
while time.time() - t0 < 105:
    t = time.time() - t0
    if t > 25 and not down_set:
        httpx.patch("http://127.0.0.1:9000/_admin/api/providers/open_meteo", json={"down": True}); down_set = True
    if t > 50 and not up_set:
        httpx.patch("http://127.0.0.1:9000/_admin/api/providers/open_meteo", json={"down": False}); up_set = True
    a = time.perf_counter()
    try:
        r = P.request("GET", "/forecast", params={"latitude": 22.8, "longitude": 86.18, "hourly": "shortwave_radiation,cloud_cover", "forecast_days": 2})
        out = "ok" if r.status_code == 200 else f"http{r.status_code}"
    except I.ProviderError as e:
        out = "circuit" if "circuit" in str(e) else "fail"
    rows.append({"t": round(t, 2), "ms": round((time.perf_counter() - a) * 1000, 1), "out": out})
    time.sleep(0.4)
json.dump(rows, open(sys.argv[1], "w"))
print(len(rows), {k: sum(1 for r in rows if r["out"] == k) for k in ("ok", "fail", "circuit")})
