"""Build the landing page's product visuals from a real replay (no invented data).

Replays 2010-08-19 (IMD observed rain; NASA GLC: NH10 / NH31A blocked near Teesta Bazar) through the risk engine and writes:
  frontend/public/landing/sikkim-replay.svg   risk cells of the Sikkim pilot grid + district lines + district HQs
  frontend/public/landing/replay.json         district rows and one cell's numbers for the page's live-HTML panes

usage: .venv/Scripts/python scripts/landing_assets.py
"""
import json, sys
from pathlib import Path
import numpy as np
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.engine import Engine, PROC  # noqa: E402

DAY = "2010-08-19"
OUT = ROOT / "frontend" / "public" / "landing"; OUT.mkdir(parents=True, exist_ok=True)
FILL = ["#16A34A", "#F5B301", "#F97316", "#DC2626"]
OPAC = [0.10, 0.55, 0.75, 0.88]

eng = Engine(); eng.set_replay(DAY)
df = eng.grids["S"]; lev = eng.results["S"]["level"]
lon0, lon1, lat0, lat1 = df.lon.min() - 0.02, df.lon.max() + 0.02, df.lat.min() - 0.02, df.lat.max() + 0.02
W = 640; k = W / (lon1 - lon0); H = int(round((lat1 - lat0) * k * 1.0))      # plate carree, fine at this size
X = lambda lo: (lo - lon0) * k
Y = lambda la: (lat1 - la) * k
c = 0.02 * k

parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="Landslide risk across Sikkim and the Darjeeling hills on 19 August 2010">',
         '<rect width="100%" height="100%" fill="#0C0D0F"/>']
for L in range(4):
    idx = np.where(lev == L)[0]
    d = "".join(f"M{X(df.lon.iat[i]) - c/2:.1f} {Y(df.lat.iat[i]) - c/2:.1f}h{c:.1f}v{c:.1f}h-{c:.1f}z" for i in idx)
    parts.append(f'<path d="{d}" fill="{FILL[L]}" fill-opacity="{OPAC[L]}"/>')

dist = gpd.read_file(PROC / "web" / "districts.geojson").clip((lon0, lat0, lon1, lat1))
dist = dist.set_geometry(dist.geometry.simplify(0.004))
for g in dist.geometry:
    for poly in getattr(g, "geoms", [g]):
        ring = getattr(poly, "exterior", None)
        if ring is None:
            continue
        pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in ring.coords)
        parts.append(f'<polygon points="{pts}" fill="none" stroke="#8A8F98" stroke-opacity=".45" stroke-width="1" stroke-dasharray="3 2"/>')

hubs = json.loads((PROC / "hubs.json").read_text()) if (PROC / "hubs.json").exists() else {}
items = hubs.items() if isinstance(hubs, dict) else [(h["name"], (h["lon"], h["lat"])) for h in hubs]
for name, v in items:
    lo, la = (v[0], v[1]) if isinstance(v, (list, tuple)) else (v["lon"], v["lat"])
    if lon0 < lo < lon1 and lat0 < la < lat1:
        parts.append(f'<circle cx="{X(lo):.1f}" cy="{Y(la):.1f}" r="4.5" fill="#0F1011" stroke="#F7F8F8" stroke-width="1.6"/>'
                     f'<text x="{X(lo) + 8:.1f}" y="{Y(la) + 4:.1f}" font-family="Inter, sans-serif" font-size="12" font-weight="500" fill="#F7F8F8" '
                     f'paint-order="stroke" stroke="#0C0D0F" stroke-width="3">{name}</text>')
parts.append("</svg>")
(OUT / "sikkim-replay.svg").write_text("".join(parts), encoding="utf-8")

rows = sorted((d for d in eng.districts.values() if d["grid"] == "S"), key=lambda d: (-d["level"], -d["n_high"]))
top = df.index[np.argmax(eng.results["S"]["score"])]
cell = eng.cell_detail(df.cell_id.iat[top])
out = {"day": DAY, "level_counts_S": np.bincount(lev, minlength=4).tolist(),
       "districts": [{k: d[k] for k in ("district", "state", "level", "level_name", "n_high", "n_cells")} for d in rows],
       "cell": {"cell_id": cell["cell_id"], "district": cell["district"], "level_name": cell["dynamic"]["level_name"],
                "score": cell["dynamic"]["score"], "antecedent_mm": cell["dynamic"]["antecedent_mm"],
                "p99_mm": {k: v["p99"] for k, v in cell["dynamic"]["pct_thresholds_mm"].items()},
                "trigger_pct": cell["dynamic"]["trigger_pct"], "rain_14d": cell["rain_series"]}}
(OUT / "replay.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({k: out[k] for k in ("day", "level_counts_S")}), "\n", json.dumps(out["districts"], indent=0)[:1500], "\n", json.dumps(out["cell"])[:800])
print("svg bytes", (OUT / "sikkim-replay.svg").stat().st_size, "size", W, H)
