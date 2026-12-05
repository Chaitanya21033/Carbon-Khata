import json, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

S = sys.argv[1]
GREEN, MINT, AMBER, BLUE, BROWN, INK, MUTED, GRID, GREY = "#0B5D3B", "#9FD5AE", "#F2A900", "#1D5FA8", "#8A5A00", "#1E2622", "#56635B", "#E4EAE5", "#B8C2BC"
plt.rcParams.update({"font.family": "Inter", "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "axes.axisbelow": True,
                     "axes.titleweight": "semibold", "axes.titlesize": 12, "axes.titlecolor": INK, "axes.titlelocation": "left", "savefig.dpi": 220, "savefig.bbox": "tight"})
d = json.load(open(f"{S}/twin.json"))["last24"]

# 1. CarbonKhata vs the no-optimiser twin, same plant, same 24 h
m = [("Energy cost (₹)", d["cost"], d["naiveCost"]), ("CO₂ (kg)", d["kg"], d["naiveKg"]),
     ("Evening-peak import (kWh)", d["eve"], d["naiveEve"]), ("Peak demand (kW)", d["peak"], d["naivePeak"])]
fig, ax = plt.subplots(figsize=(8.6, 3.6))
y = np.arange(len(m))[::-1]
ax.barh(y + 0.19, [100] * len(m), height=0.36, color=GREY, label="Same plant without the EMS (naive twin)")
ax.barh(y - 0.19, [a / b * 100 for _, a, b in m], height=0.36, color=GREEN, label="With CarbonKhata EMS")
for yi, (lab, a, b) in zip(y, m):
    pct = (1 - a / b) * 100
    fmt = (lambda v: f"₹{v:,.0f}") if "₹" in lab else (lambda v: f"{v:,.0f}")
    ax.text(101, yi + 0.19, fmt(b), va="center", fontsize=8.5, color=MUTED)
    ax.text(a / b * 100 + 1, yi - 0.19, f"{fmt(a)}   −{pct:.1f}%", va="center", fontsize=9, color=GREEN, fontweight="semibold")
ax.set_yticks(y); ax.set_yticklabels([x[0] for x in m]); ax.set_xlim(0, 125); ax.set_xticks([0, 25, 50, 75, 100]); ax.set_xticklabels(["0", "25", "50", "75", "100 = without EMS"])
ax.grid(axis="y", visible=False)
ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.12), ncol=2, fontsize=8.5)
ax.set_title("Measured over the last 24 h of the demo plant: EMS vs the same plant without it")
fig.savefig(f"{S}/fig/impact.png", facecolor="white"); plt.close(fig)

# 2. where the 24 h of energy came from
k = d["kwh"]
src = [("Green open access", k["green"], GREEN), ("Rooftop solar", k["solar"], AMBER), ("DISCOM tariff", k["discom"], GREY), ("Gas genset (CHP)", k["genset"], BROWN),
       ("Battery discharge", k["bess"], BLUE), ("Exchange real-time", k["rtm"], MINT), ("Exchange day-ahead", k["dam"], "#C7D9F0")]
src = [s for s in src if s[1] > 1]
tot = sum(s[1] for s in src)
fig, ax = plt.subplots(figsize=(8.6, 1.9))
left = 0
for name, v, c in src:
    ax.barh(0, v, left=left, color=c, height=0.55, edgecolor="white", linewidth=1.5)
    if v / tot > 0.06:
        ax.text(left + v / 2, 0, f"{v / tot * 100:.0f}%", ha="center", va="center", fontsize=9, color="white" if c in (GREEN, BROWN, BLUE) else INK, fontweight="semibold")
    left += v
ax.set_xlim(0, tot); ax.set_yticks([]); ax.set_xlabel(f"kWh over the last 24 h (total {tot:,.0f} kWh)"); ax.grid(False)
for s in ("left", "bottom"): ax.spines[s].set_visible(False)
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=c, label=f"{n} · {v:,.0f}") for n, v, c in src], frameon=False, ncol=3, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.45))
ax.set_title("Where the plant's power came from, as dispatched by the EMS")
fig.savefig(f"{S}/fig/mix.png", facecolor="white"); plt.close(fig)
print({n: round(v) for n, v, _ in src}, round(tot))
