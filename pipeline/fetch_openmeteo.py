"""Fetch ERA5 soil moisture (+ precipitation) from the Open-Meteo archive API, and the 7-day forecast.

No API key. Multiple coordinates per call; every response cached under data/cache/openmeteo/.
Stops cleanly on HTTP 429 (rate limit) -> callers fall back to labelled defaults.

usage: python fetch_openmeteo.py sikkim_hist | ner_recent | ner_forecast | ner_live | ner_nowcast
"""
import json, os, sys, time, hashlib
from datetime import date, datetime, timedelta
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


# ------------------------------------------------------------------ daily call budget (free tier: 10 000 calls/day)
QUOTA_FILE = CACHE / "openmeteo_quota.json"
DAILY_BUDGET = float(os.getenv("LEWS_OM_DAILY_BUDGET", "9000"))   # headroom under the 10 000/day free limit


def call_weight(n_locations: int, n_days: int, n_vars: int) -> float:
    """Estimated Open-Meteo call units. Each location counts at least once; longer ranges (> 14 days) and many
    variables (> 10) are assumed to count proportionally more (conservative estimate - the published terms only
    give the per-minute/hour/day limits)."""
    return n_locations * max(1.0, n_days / 14) * max(1.0, n_vars / 10)


def quota_used(today: str | None = None) -> float:
    today = today or datetime.utcnow().strftime("%Y-%m-%d")
    try:
        d = json.loads(QUOTA_FILE.read_text())
        return float(d["calls"]) if d.get("day") == today else 0.0
    except Exception:
        return 0.0


def quota_spend(units: float):
    today = datetime.utcnow().strftime("%Y-%m-%d")
    QUOTA_FILE.write_text(json.dumps({"day": today, "calls": round(quota_used(today) + units, 2)}))


def quota_allows(units: float) -> bool:
    return quota_used() + units <= DAILY_BUDGET


def get(url, params, tag, use_cache=True, timeout=180):
    key = hashlib.md5((url + json.dumps(params, sort_keys=True)).encode()).hexdigest()[:16]
    f = OUT / f"{tag}_{key}.json"
    if use_cache and f.exists():
        return json.loads(f.read_text())
    r = requests.get(url, params=params, timeout=timeout)
    if r.status_code == 429:
        raise RuntimeError("RATE_LIMIT " + r.text[:200])
    r.raise_for_status()
    data = r.json(); data = data if isinstance(data, list) else [data]
    if use_cache:
        f.write_text(json.dumps(data))
    return data


def get_retry(url, params, tag, tries=2, wait_s=5.0, **kw):
    """`get` with one retry on timeouts / connection errors (not on rate limits: those need the quota to reset)."""
    for k in range(tries):
        try:
            return get(url, params, tag, **kw)
        except RuntimeError:
            raise                                    # RATE_LIMIT
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(wait_s)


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


LIVE_FILE = PROC / "openmeteo_ner_live.json"
LIVE_PAST_DAYS, LIVE_FORECAST_DAYS = 13, 4      # 13 past days + today + 3 future days


def parse_live_point(d):
    """One Open-Meteo forecast response -> {'rain': [daily mm], 'sm': [daily mean m3/m3]} aligned to daily['time']."""
    days = d["daily"]["time"]
    rain = [None if v is None else float(v) for v in d["daily"]["precipitation_sum"]]
    sm_h = d.get("hourly", {}).get("soil_moisture_3_to_9cm") or []
    t_h = d.get("hourly", {}).get("time") or []
    by_day = {}
    for t, v in zip(t_h, sm_h):
        if v is not None:
            by_day.setdefault(t[:10], []).append(v)
    sm = [round(sum(by_day[x]) / len(by_day[x]), 4) if by_day.get(x) else None for x in days]
    return days, {"rain": rain, "sm": sm}


def fetch_live(points=None, size=40, pause=15.0, min_coverage=0.8, log=print):
    """Fetch recent (model analysis) + forecast rain and soil moisture for all NER pixels.

    Never uses the request cache. Writes LIVE_FILE atomically only if >= min_coverage of pixels succeeded,
    so a failed / partial refresh never replaces good data. Returns a status dict; never raises.
    """
    pts = points or imd_pixels()
    base = dict(daily="precipitation_sum", hourly="soil_moisture_3_to_9cm", past_days=LIVE_PAST_DAYS,
                forecast_days=LIVE_FORECAST_DAYS, timezone="Asia/Kolkata")
    out, days, err = {}, None, None
    units = call_weight(len(pts), LIVE_PAST_DAYS + LIVE_FORECAST_DAYS, 2)
    if not quota_allows(units):
        return {"ok": False, "points": 0, "of": len(pts), "fetched_at": datetime.now().isoformat(timespec="seconds"),
                "error": f"skipped: daily call budget ({quota_used():.0f}+{units:.0f} > {DAILY_BUDGET:.0f})"}
    for i in range(0, len(pts), size):
        chunk = pts[i:i + size]
        p = dict(base, latitude=",".join(f"{a:.3f}" for a, _ in chunk), longitude=",".join(f"{b:.3f}" for _, b in chunk))
        try:
            quota_spend(call_weight(len(chunk), LIVE_PAST_DAYS + LIVE_FORECAST_DAYS, 2))
            data = get_retry(FORECAST, p, "live", use_cache=False, timeout=60)
        except Exception as e:  # offline, rate limit, HTTP error
            err = str(e)[:300]; log(f"live fetch stopped at {i}/{len(pts)}: {err}"); break
        for (la, lo), d in zip(chunk, data):
            days, rec = parse_live_point(d)
            out[f"{la:.2f},{lo:.2f}"] = rec
        log(f"live: {min(i + size, len(pts))}/{len(pts)}")
        if i + size < len(pts):
            time.sleep(pause)
    coverage = len(out) / max(len(pts), 1)
    fetched_at = datetime.now().isoformat(timespec="seconds")
    if coverage < min_coverage or days is None:
        return {"ok": False, "points": len(out), "of": len(pts), "fetched_at": fetched_at, "error": err or "low coverage"}
    payload = {"fetched_at": fetched_at, "days": days, "today_index": LIVE_PAST_DAYS,
               "source": "Open-Meteo forecast API (weather-model analysis for past days + forecast)", "points": out}
    tmp = LIVE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload)); os.replace(tmp, LIVE_FILE)
    return {"ok": True, "points": len(out), "of": len(pts), "fetched_at": fetched_at, "error": err}


NOWCAST_FILE = PROC / "openmeteo_ner_nowcast.json"


def nowcast_points(all_points=None):
    """0.5 deg subsample of the 0.25 deg IMD land pixels (every 2nd row and column), ~1/4 of the pixels."""
    pts = all_points or imd_pixels()
    return [(a, b) for a, b in pts if round(a / 0.25) % 2 == 0 and round(b / 0.25) % 2 == 0]


def parse_nowcast_point(d, now: datetime):
    """Hourly precipitation -> today's total (analysis for past hours + latest forecast for the rest of the day)
    and the rolling last-1 h / 3 h / 24 h totals up to the current hour (model values, not gauge observations)."""
    t = d["hourly"]["time"]; v = [0.0 if x is None else float(x) for x in d["hourly"]["precipitation"]]
    today = now.strftime("%Y-%m-%d"); cur = now.strftime("%Y-%m-%dT%H:00")
    upto = [x for tt, x in zip(t, v) if tt <= cur]
    return {"today_mm": round(sum(x for tt, x in zip(t, v) if tt.startswith(today)), 2),
            "last1h_mm": round(sum(upto[-1:]), 2), "last3h_mm": round(sum(upto[-3:]), 2),
            "last24h_mm": round(sum(upto[-24:]), 2)}


def fetch_nowcast(points=None, size=50, pause=5.0, min_coverage=0.8, log=print, now=None):
    """Hourly-resolution rain for the subsampled pixels (1 call unit per location). Writes NOWCAST_FILE atomically
    only on good coverage; respects the daily call budget. Returns a status dict; never raises."""
    pts = points or nowcast_points()
    now = now or datetime.now()
    units = call_weight(len(pts), 3, 1)
    fetched_at = now.isoformat(timespec="seconds")
    if not quota_allows(units):
        return {"ok": False, "points": 0, "of": len(pts), "fetched_at": fetched_at,
                "error": f"skipped: daily call budget ({quota_used():.0f}+{units:.0f} > {DAILY_BUDGET:.0f})"}
    base = dict(hourly="precipitation", past_days=1, forecast_days=2, timezone="Asia/Kolkata")
    out, err = {}, None
    for i in range(0, len(pts), size):
        chunk = pts[i:i + size]
        p = dict(base, latitude=",".join(f"{a:.3f}" for a, _ in chunk), longitude=",".join(f"{b:.3f}" for _, b in chunk))
        try:
            quota_spend(call_weight(len(chunk), 3, 1))
            data = get_retry(FORECAST, p, "nowcast", use_cache=False, timeout=60)
        except Exception as e:
            err = str(e)[:300]; log(f"nowcast fetch stopped at {i}/{len(pts)}: {err}"); break
        for (la, lo), d in zip(chunk, data):
            out[f"{la:.2f},{lo:.2f}"] = parse_nowcast_point(d, now)
        if i + size < len(pts):
            time.sleep(pause)
    coverage = len(out) / max(len(pts), 1)
    if coverage < min_coverage:
        return {"ok": False, "points": len(out), "of": len(pts), "fetched_at": fetched_at, "error": err or "low coverage"}
    payload = {"fetched_at": fetched_at, "day": now.strftime("%Y-%m-%d"), "hour": now.strftime("%H:00"),
               "source": "Open-Meteo forecast API, hourly precipitation (0.5 deg subsample)", "points": out}
    tmp = NOWCAST_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload)); os.replace(tmp, NOWCAST_FILE)
    return {"ok": True, "points": len(out), "of": len(pts), "fetched_at": fetched_at, "error": err}


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "ner_live":
        print(fetch_live()); sys.exit(0)
    if mode == "ner_nowcast":
        print(fetch_nowcast()); sys.exit(0)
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
