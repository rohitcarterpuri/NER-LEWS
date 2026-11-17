"""Real-time data feeds (all optional, all fail-safe: offline / rate-limited / no credentials -> keep last good data).

  weather   full Open-Meteo refresh, all 565 NER pixels: 13 past days + today + 3-day forecast + soil moisture
            (every LEWS_LIVE_REFRESH_MIN, default 360 min)
  nowcast   Open-Meteo hourly rain for a 0.5 deg subsample (~145 pixels) -> updates today's rain everywhere
            (every LEWS_NOWCAST_MIN, default 60 min; weather models update hourly at best)
  imerg     NASA GPM IMERG Early Run satellite rain, last 24 h, ~4-5 h latency (every LEWS_IMERG_MIN, default 30 min;
            needs a free NASA Earthdata login)

A shared daily call budget (pipeline/fetch_openmeteo.py, LEWS_OM_DAILY_BUDGET) keeps the two Open-Meteo jobs under
the free 10 000 calls/day limit. Sensors are not polled: they push to POST /api/ingest/readings (see realtime.py).
"""
from __future__ import annotations
import logging, os, sys, threading
from datetime import datetime
from .engine import ROOT
from . import db

sys.path.insert(0, str(ROOT / "pipeline"))
log = logging.getLogger("live")
ENABLED = os.getenv("LEWS_LIVE", "1") != "0"
REFRESH_MIN = int(os.getenv("LEWS_LIVE_REFRESH_MIN", "360"))
NOWCAST_MIN = int(os.getenv("LEWS_NOWCAST_MIN", "60"))
IMERG_MIN = int(os.getenv("LEWS_IMERG_MIN", "30"))

FEEDS = {k: {"lock": threading.Lock(), "last_attempt": None, "last_result": None, "last_ok": None}
         for k in ("weather", "nowcast", "imerg")}



def record_snapshot(districts: dict, source: str):
    """One trend row per district (only for real data, never simulations or replays)."""
    ts = datetime.now().isoformat(timespec="seconds")
    for d in districts.values():
        db.x("INSERT INTO risk_snapshots(ts, district, state, level, max_score, n_high, source) VALUES(?,?,?,?,?,?,?)",
             (ts, d["district"], d["state"], d["level"], d["max_score"], d["n_high"], source))


def _run(feed: str, fetch, apply, state: dict, recompute) -> dict:
    f = FEEDS[feed]
    if not f["lock"].acquire(blocking=False):
        return {"ok": False, "error": f"{feed} refresh already running"}
    try:
        f["last_attempt"] = datetime.now().isoformat(timespec="seconds")
        try:
            res = fetch()
        except Exception as e:
            res = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        f["last_result"] = res
        if not res.get("ok"):
            log.warning("%s refresh failed (keeping cached data): %s", feed, res.get("error"))
            return res
        f["last_ok"] = res.get("fetched_at")
        eng = state.get("engine")
        if eng is not None:
            apply(eng)
            if eng.scenario["mode"].startswith("live"):
                recompute(f"{feed} refresh")
                if feed == "weather" and not eng.is_simulated():
                    record_snapshot(eng.districts, "live")
        log.info("%s refresh ok: %s", feed, {k: v for k, v in res.items() if k != "ok"})
        return res
    finally:
        f["lock"].release()


def refresh_live(state: dict, recompute) -> dict:
    """Full weather refresh: fetch all pixels, reload the engine if it is in live mode, recompute + alert."""
    def fetch():
        from fetch_openmeteo import fetch_live
        return fetch_live(log=lambda m: log.info(m))

    def apply(eng):
        if eng.scenario["mode"].startswith("live"):
            eng.set_live()
    res = _run("weather", fetch, apply, state, recompute)
    # a nowcast older than the new file is ignored (engine.overlay_status), so fetch a fresh one straight away
    # instead of losing today's hourly update until the next nowcast tick
    if res.get("ok") and ENABLED:
        refresh_nowcast(state, recompute)
    return res


def refresh_nowcast(state: dict, recompute) -> dict:
    def fetch():
        from fetch_openmeteo import fetch_nowcast
        return fetch_nowcast(log=lambda m: log.info(m))
    return _run("nowcast", fetch, lambda eng: eng.load_nowcast(compute=False), state, recompute)


def refresh_all(state: dict, recompute) -> dict:
    """Every network feed, in the order that keeps them all usable: the full weather refresh first, then the nowcast
    (a nowcast older than the weather file is ignored, D35; refresh_live already chains one after a success, so the
    nowcast runs on its own only if the weather refresh failed or was busy). IMERG goes on its own thread, in parallel:
    it is a different server and does not interact with the other two."""
    started = []
    if imerg_enabled() and not FEEDS["imerg"]["lock"].locked():
        threading.Thread(target=refresh_imerg, args=(state, recompute), daemon=True, name="imerg-all").start()
        started.append("imerg")

    def chain():
        if not refresh_live(state, recompute).get("ok"):
            refresh_nowcast(state, recompute)
    busy = FEEDS["weather"]["lock"].locked() and FEEDS["nowcast"]["lock"].locked()
    if not busy:
        threading.Thread(target=chain, daemon=True, name="weather-all").start()
        started += ["weather", "nowcast"]
    return {"started": started, "skipped": [f for f in ("weather", "nowcast", "imerg") if f not in started]}


def imerg_enabled() -> bool:
    try:
        from fetch_imerg import enabled
        return enabled()
    except Exception:
        return False


def refresh_imerg(state: dict, recompute) -> dict:
    def fetch():
        from fetch_imerg import fetch_imerg
        return fetch_imerg(log=lambda m: log.info(m))
    return _run("imerg", fetch, lambda eng: eng.load_imerg(compute=False), state, recompute)


def due_at_startup(feed: str) -> bool:
    """Skip the startup fetch when the cached file is younger than the feed interval (restarts must not burn quota)."""
    from .engine import LIVE_FILE, NOWCAST_FILE, IMERG_FILE
    f, every = {"weather": (LIVE_FILE, REFRESH_MIN), "nowcast": (NOWCAST_FILE, NOWCAST_MIN), "imerg": (IMERG_FILE, IMERG_MIN)}[feed]
    try:
        import json
        age_min = (datetime.now() - datetime.fromisoformat(json.loads(f.read_text())["fetched_at"])).total_seconds() / 60
        return age_min >= every
    except Exception:
        return True


def feeds_status() -> dict:
    from fetch_openmeteo import quota_used, DAILY_BUDGET
    every = {"weather": REFRESH_MIN, "nowcast": NOWCAST_MIN, "imerg": IMERG_MIN}
    out = {k: {"enabled": ENABLED and (k != "imerg" or imerg_enabled()), "every_min": every[k],
               "running": f["lock"].locked(), "last_attempt": f["last_attempt"], "last_ok": f["last_ok"],
               "last_result": f["last_result"]} for k, f in FEEDS.items()}
    out["openmeteo_quota"] = {"used_today": round(quota_used(), 1), "daily_budget": DAILY_BUDGET,
                              "note": "estimated call units, UTC day; free tier limit 10 000/day"}
    return out
