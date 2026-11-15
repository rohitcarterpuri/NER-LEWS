"""Live data refresh: pull recent + forecast rain / soil moisture from Open-Meteo and re-run risk.

Runs from the APScheduler job `live_refresh` (every LEWS_LIVE_REFRESH_MIN minutes, default 180) and once in a
background thread at startup. Offline or rate-limited -> logs and keeps the last good file (never raises).
"""
from __future__ import annotations
import logging, os, sys, threading
from datetime import datetime
from .engine import ROOT
from . import db

sys.path.insert(0, str(ROOT / "pipeline"))
log = logging.getLogger("live")
_lock = threading.Lock()
STATUS: dict = {"last_attempt": None, "last_result": None}
REFRESH_MIN = int(os.getenv("LEWS_LIVE_REFRESH_MIN", "180"))
ENABLED = os.getenv("LEWS_LIVE", "1") != "0"


def record_snapshot(districts: dict, source: str):
    """One trend row per district (only for real live data, never simulations or replays)."""
    ts = datetime.now().isoformat(timespec="seconds")
    for d in districts.values():
        db.x("INSERT INTO risk_snapshots(ts, district, state, level, max_score, n_high, source) VALUES(?,?,?,?,?,?,?)",
             (ts, d["district"], d["state"], d["level"], d["max_score"], d["n_high"], source))


def refresh_live(state: dict, recompute) -> dict:
    """Fetch, reload the engine if it is in live mode, recompute + alert, record a trend snapshot."""
    if not _lock.acquire(blocking=False):
        return {"ok": False, "error": "refresh already running"}
    try:
        STATUS["last_attempt"] = datetime.now().isoformat(timespec="seconds")
        try:
            from fetch_openmeteo import fetch_live   # pipeline module
            res = fetch_live(log=lambda m: log.info(m))
        except Exception as e:
            res = {"ok": False, "error": f"{type(e).__name__}: {e}"[:300]}
        STATUS["last_result"] = res
        if not res.get("ok"):
            log.warning("live refresh failed (keeping cached data): %s", res.get("error"))
            return res
        eng = state.get("engine")
        if eng is not None and eng.scenario["mode"].startswith("live"):
            eng.set_live()
            recompute("live data refresh")
            if eng.sim is None and not eng.gauges:
                record_snapshot(eng.districts, "live")
        log.info("live refresh ok: %s/%s points", res.get("points"), res.get("of"))
        return res
    finally:
        _lock.release()
