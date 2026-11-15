"""Fill missing Sikkim soil-moisture history points one at a time (merges into openmeteo_sikkim_hist.json)."""
import json, time
from fetch_openmeteo import imd_pixels, get, ARCHIVE
from common import PROC

f = PROC / "openmeteo_sikkim_hist.json"
d = json.loads(f.read_text())
pts = [(a, b) for a, b in imd_pixels() if 26.7 <= a <= 28.3 and 87.95 <= b <= 89.05]
todo = [(a, b) for a, b in pts if f"{a:.2f},{b:.2f}" not in d["points"]]
print("missing", len(todo), "of", len(pts))
for a, b in todo:
    try:
        r = get(ARCHIVE, dict(start_date="2007-01-01", end_date="2016-12-31", daily="precipitation_sum,soil_moisture_0_to_7cm_mean",
                              timezone="Asia/Kolkata", latitude=f"{a:.3f}", longitude=f"{b:.3f}"), "sik1")
    except Exception as e:
        print("STOP:", e); break
    d["points"][f"{a:.2f},{b:.2f}"] = r[0]["daily"]
    f.write_text(json.dumps(d)); print("got", a, b, flush=True)
    time.sleep(35)
print("now", len(d["points"]), "points")
