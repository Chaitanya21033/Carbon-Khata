import json, math, sys
sys.path.insert(0, "/home/user/Carbon-Khata")
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from mockapis.hub.profiles import PROFILES

S = sys.argv[1]
FIG = f"{S}/fig"
GREEN, GREEN2, MINT, AMBER, BLUE, BROWN, INK, MUTED, GRID, RED = "#0B5D3B", "#3F8F63", "#9FD5AE", "#F2A900", "#1D5FA8", "#8A5A00", "#1E2622", "#56635B", "#E4EAE5", "#B42318"
PRI = {"Go live now": GREEN, "Go live at pilot": BLUE, "Keep optional": AMBER, "No API": "#B8C2BC"}
plt.rcParams.update({"font.family": "Inter", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
                     "axes.titleweight": "semibold", "axes.titlesize": 12, "axes.titlecolor": INK, "axes.titlelocation": "left", "savefig.dpi": 220, "savefig.bbox": "tight"})
cat = json.load(open(f"{S}/catalog.json"))

def save(fig, name):
    fig.savefig(f"{FIG}/{name}.png", facecolor="white")
    plt.close(fig)
    print("fig", name)

# 1. portfolio by category
cats = list(dict.fromkeys(c["cat"] for c in cat))
fig, ax = plt.subplots(figsize=(8.6, 3.9))
left = np.zeros(len(cats))
for p, col in PRI.items():
    v = np.array([sum(1 for c in cat if c["cat"] == k and c["priority"] == p) for k in cats])
    ax.barh(cats, v, left=left, color=col, label=f"{p} ({int(v.sum())})", height=0.62, edgecolor="white", linewidth=1.2)
    for i, (l, n) in enumerate(zip(left, v)):
        if n:
            ax.text(l + n / 2, i, str(n), ha="center", va="center", color="white" if p != "No API" else INK, fontsize=9, fontweight="semibold")
    left += v
ax.invert_yaxis(); ax.grid(axis="y", visible=False); ax.set_xlabel("Number of APIs")
ax.legend(ncol=4, frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.16), fontsize=9)
ax.set_title("37 APIs assessed · 31 integrated (each with a realistic dummy) · 6 have no usable API")
save(fig, "portfolio")

# 2. cost-benefit matrix
fig, ax = plt.subplots(figsize=(8.6, 6.2))
ax.axhspan(3.5, 5.6, xmin=0, xmax=0.385, color="#EAF4EE", zorder=0); ax.axhspan(3.5, 5.6, xmin=0.385, xmax=1, color="#EEF3FA", zorder=0)
ax.axhspan(0.4, 3.5, xmin=0, xmax=0.385, color="#FBF6E8", zorder=0); ax.axhspan(0.4, 3.5, xmin=0.385, xmax=1, color="#F4F4F2", zorder=0)
for (x, y, t) in ((0.55, 5.45, "QUICK WINS"), (2.6, 5.45, "STRATEGIC: SECURE ACCESS"), (0.55, 0.55, "CHEAP EXTRAS"), (2.6, 0.55, "AVOID / WAIT")):
    ax.text(x, y, t, fontsize=8.5, color=MUTED, fontweight="semibold", va="center")
groups = {}
for c in cat:
    groups.setdefault((c["effort"], c["benefit"]), []).append(c)
def _short(n):
    n = n.split(" (")[0]
    for a, b in (("Document AI / Textract", "Document AI"), ("AWS IoT Core / Azure IoT Hub", "AWS / Azure IoT"), ("GS1 DataKart / Digital Link", "GS1 DataKart"),
                 ("GST e-invoice / e-way bill", "E-way bill"), ("DISCOM smart meter", "Smart meter (HES)"), ("Reference FX", "FX (ECB)"), ("IEX member API", "IEX"), ("Modbus TCP / MQTT", "Modbus / MQTT")):
        n = n.replace(a, b)
    return n
for (ex_, by), cs in groups.items():
    k = len(cs)
    for i, c in enumerate(cs):
        x, y = ex_ - 0.42, by + (i - (k - 1) / 2) * 0.2
        ax.scatter(x, y, s=46, color=PRI[c["priority"]], edgecolor="white", linewidth=1, zorder=3)
        ax.text(x + 0.07, y, _short(c["name"]), fontsize=6.6, va="center", color=INK if c["priority"] != "No API" else "#8A948E", zorder=4)
ax.set_xlim(0.45, 5.75); ax.set_ylim(0.4, 5.6); ax.axvline(2.5, color="#C9D3CC", lw=1); ax.axhline(3.5, color="#C9D3CC", lw=1)
ax.set_xlabel("Cost + difficulty of access  →  (1 free & open … 5 licence or no API)"); ax.set_ylabel("Benefit to plants and OEMs  →")
ax.set_xticks([x - 0.42 for x in range(1, 6)]); ax.set_xticklabels(range(1, 6)); ax.set_yticks(range(1, 6)); ax.grid(False)
from matplotlib.lines import Line2D
ax.legend(handles=[Line2D([], [], marker="o", ls="", color=v, label=k, markersize=8) for k, v in PRI.items()], frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.1), fontsize=9)
ax.set_title("Cost-benefit matrix: where to spend first")
save(fig, "matrix")

# 3. latency profile of all 30 providers
rows = []
for pid, p in PROFILES.items():
    s = math.log(p["p95"] / p["p50"]) / 1.645
    rows.append((p["name"].split(" (")[0].replace(" forecast", ""), p["p50"], p["p95"], p["p50"] * math.exp(2.326 * s), (p["err5xx"] + p["timeout"]) * 100))
rows.sort(key=lambda r: r[1])
fig, ax = plt.subplots(figsize=(8.6, 8.2))
y = np.arange(len(rows))
ax.hlines(y, [r[1] for r in rows], [r[3] for r in rows], color=MINT, lw=5, zorder=2)
ax.scatter([r[1] for r in rows], y, color=GREEN, s=36, zorder=3, label="p50 (median)")
ax.scatter([r[2] for r in rows], y, color=AMBER, s=36, zorder=3, label="p95")
ax.scatter([r[3] for r in rows], y, color=RED, s=22, zorder=3, marker="|", label="p99")
for i, r in enumerate(rows):
    ax.text(r[3] * 1.12, i, f"{r[4]:.1f}% fail", va="center", fontsize=7.5, color=MUTED)
ax.set_yticks(y); ax.set_yticklabels([r[0] for r in rows], fontsize=8.2); ax.set_xscale("log")
ax.set_xticks([50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]); ax.set_xticklabels(["50", "100", "200", "500", "1 s", "2 s", "5 s", "10 s", "20 s"])
ax.set_xlim(40, 30000); ax.set_xlabel("Round-trip latency (ms, log scale) · failure = 5xx + timeouts per request"); ax.grid(axis="y", visible=False)
ax.legend(frameon=False, loc="lower right", fontsize=9)
ax.set_title("Behaviour profile of the 30 dummy APIs (engineering assumptions)")
save(fig, "latency")

# 4. jitter: lognormal distributions
fig, ax = plt.subplots(figsize=(8.6, 3.6))
x = np.linspace(1, 6000, 3000)
for pid, col in (("open_meteo", GREEN), ("cashfree", BLUE), ("hes", AMBER)):
    p = PROFILES[pid]; s = math.log(p["p95"] / p["p50"]) / 1.645; mu = math.log(p["p50"])
    pdf = np.exp(-(np.log(x) - mu) ** 2 / (2 * s * s)) / (x * s * math.sqrt(2 * math.pi))
    ax.plot(x, pdf / pdf.max(), color=col, lw=2, label=f"{p['name'].split(' (')[0]}: p50 {p['p50']} ms, p95 {p['p95']} ms")
    ax.fill_between(x, pdf / pdf.max(), color=col, alpha=0.08)
ax.set_xlim(0, 5000); ax.set_yticks([]); ax.set_xlabel("Latency of one call (ms)"); ax.set_ylabel("Relative frequency")
ax.legend(frameon=False, fontsize=8.5)
ax.set_title("Jitter is modelled, not averaged: lognormal latency with a long right tail")
save(fig, "jitter")

# 5. measured experiment
try:
    ex = json.load(open(f"{S}/experiment.json"))
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    ax.axvspan(25, 50, color="#FDECEA", zorder=0); ax.text(37.5, 0.62, "provider outage\n(switched on in the\ncontrol room)", transform=ax.get_xaxis_transform(), ha="center", va="top", fontsize=8, color=RED)
    col = {"ok": GREEN, "fail": RED, "circuit": AMBER}
    lab = {"ok": "answered", "fail": "failed after retries", "circuit": "circuit open: failed fast"}
    for k in ("ok", "fail", "circuit"):
        pts = [r for r in ex if r["out"].startswith(k[:4]) or (k == "fail" and r["out"].startswith("http"))]
        pts = [r for r in ex if (r["out"] == k) or (k == "fail" and r["out"].startswith("http"))]
        if pts:
            ax.scatter([r["t"] for r in pts], [max(r["ms"], 0.5) for r in pts], s=16, color=col[k], label=f"{lab[k]} ({len(pts)})", zorder=3)
    ax.annotate("circuit half-opens after 60 s,\ntest call succeeds, traffic resumes", (89.5, 0.5), xytext=(62, 25), fontsize=7.5, color=MUTED, arrowprops=dict(arrowstyle="->", color=MUTED, lw=0.8))
    ax.text(60, 1.6, "screens show the last good value, marked as stale", ha="center", fontsize=7.5, color="#8A5A00")
    ax.set_yscale("log"); ax.set_xlabel("Seconds into the run"); ax.set_ylabel("Client-side time per call (ms)")
    ax.legend(frameon=False, fontsize=8.5, loc="upper left", bbox_to_anchor=(0, -0.18), ncol=3)
    ax.set_title("Measured: product client vs the Open-Meteo dummy during an outage")
    save(fig, "experiment")
except FileNotFoundError:
    print("no experiment yet")
