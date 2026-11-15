"""Fetch ERA5 soil moisture (+ precipitation) from the Open-Meteo archive API, and the 7-day forecast.

No API key. Multiple coordinates per call; every response cached under data/cache/openmeteo/.
Stops cleanly on HTTP 429 (rate limit) -> callers fall back to labelled defaults.

usage: python fetch_openmeteo.py sikkim_hist | ner_recent | ner_forecast
"""
import json, sys, time, hashlib
from datetime import date, timedelta
import numpy as np, requests
from common import CACHE, PROC

OUT = CACHE / "openmeteo"; OUT.mkdir(exist_ok=True)
ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST = "https://api.open-meteo.com/v1/forecast"


def imd_pixels():
    z = np.load(PROC / "imd_ner.npz")
    land = ~np.isnan(z["rain"][-200:]).all(axis=0)
    yy, xx = np.where(land)
    return [(float(z["lat"][y]), float(z["lon"][x])) for y, x in zip(yy, xx)]


def get(url, params, tag):
    key = hashlib.md5((url + json.dumps(params, sort_keys=True)).encode()).hexdigest()[:16]
    f = OUT / f"{tag}_{key}.json"
    if f.exists():
        return json.loads(f.read_text())
    r = requests.get(url, params=params, timeout=180)
    if r.status_code == 429:
        raise RuntimeError("RATE_LIMIT " + r.text[:200])
    r.raise_for_status()
    data = r.json(); data = data if isinstance(data, list) else [data]
    f.write_text(json.dumps(data)); return data


def batched(points, url, base, tag, size, pause=1.5):
    res = {}
    for i in range(0, len(points), size):
        chunk = points[i:i + size]
        p = dict(base, latitude=",".join(f"{a:.3f}" for a, _ in chunk), longitude=",".join(f"{b:.3f}" for _, b in chunk))
        try:
            data = get(url, p, tag)
        except Exception as e:
            print("STOP:", e); break
        for (la, lo), d in zip(chunk, data):
            res[f"{la:.2f},{lo:.2f}"] = d["daily"]
        print(f"{tag}: {min(i + size, len(points))}/{len(points)}", flush=True); time.sleep(pause)
    return res


if __name__ == "__main__":
    mode = sys.argv[1]
    pts = imd_pixels()
    if mode == "sikkim_hist":
        pts = [(a, b) for a, b in pts if 26.7 <= a <= 28.3 and 87.95 <= b <= 89.05]
        res = batched(pts, ARCHIVE, dict(start_date="2007-01-01", end_date="2016-12-31",
                                         daily="precipitation_sum,soil_moisture_0_to_7cm_mean", timezone="Asia/Kolkata"),
                      "sik", 4)
    elif mode == "ner_recent":
        end = date.today() - timedelta(days=6); start = end - timedelta(days=44)
        res = batched(pts, ARCHIVE, dict(start_date=str(start), end_date=str(end),
                                         daily="precipitation_sum,soil_moisture_0_to_7cm_mean", timezone="Asia/Kolkata"),
                      "rec", 40, pause=15)
    elif mode == "ner_forecast":
        res = batched(pts, FORECAST, dict(daily="precipitation_sum", hourly="soil_moisture_0_to_1cm",
                                          forecast_days=7, past_days=2, timezone="Asia/Kolkata"), "fc", 100)
    (PROC / f"openmeteo_{mode}.json").write_text(json.dumps({"fetched": str(date.today()), "points": res}))
    print("saved", mode, len(res), "of", len(pts), "points")
