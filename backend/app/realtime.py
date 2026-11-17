"""Instant path: sensor reading -> in-memory sensor state -> debounced recompute (~1 s) -> SSE 'risk' + 'alert' events.

* Sensors are registered by an officer (POST /api/sensors) and get a per-device API key (shown once, stored hashed).
  Devices POST readings with header `X-Sensor-Key`; officers can still post with their login token.
* Rain (rain_mm_24h rolling total, or rain_mm increments) and soil moisture feed the risk model; other types
  (tilt_deg, piezometer_kpa, ...) are stored and shown but do not change risk (no validated thresholds).
* Recomputes are debounced so a burst of readings from many sensors costs one recompute (~0.4 s for both grids +
  roads), not one per reading.
* The simulated storm feed (Simulate tab switch) drives three simulated gauges and one soil-moisture probe through the
  same ingest path, labelled simulated everywhere.
"""
from __future__ import annotations
import hashlib, logging, os, secrets, threading, time
from datetime import datetime, timedelta
from . import db
from .engine import RAIN_TYPES, SM_TYPES, SENSOR_TTL_H

log = logging.getLogger("realtime")
SENSOR_TYPES = sorted(RAIN_TYPES | SM_TYPES | {"tilt_deg", "piezometer_kpa", "other"})
LIMITS = {"rain_mm_24h": (0, 2000), "rain_mm": (0, 500), "soil_moisture": (0, 100),
          "tilt_deg": (-90, 90), "piezometer_kpa": (-1000, 10000)}

def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def register_sensor(sensor_id, name, sensor_type, lon, lat, simulated, user) -> str:
    """Create or re-key a sensor; returns the new plaintext key (only time it is visible)."""
    key = "lews_" + secrets.token_urlsafe(24)
    db.x("INSERT INTO sensors(sensor_id, name, sensor_type, lon, lat, key_hash, simulated, created_by, created_at) "
         "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(sensor_id) DO UPDATE SET name=excluded.name, sensor_type=excluded.sensor_type, "
         "lon=excluded.lon, lat=excluded.lat, key_hash=excluded.key_hash, simulated=excluded.simulated",
         (sensor_id, name, sensor_type, lon, lat, _hash(key), int(simulated), user, datetime.now().isoformat(timespec="seconds")))
    return key


def sensor_for_key(key: str | None):
    if not key:
        return None
    return db.q("SELECT * FROM sensors WHERE key_hash=?", (_hash(key),), one=True)


def validate(r: dict) -> str | None:
    if r["sensor_type"] not in SENSOR_TYPES:
        return f"unknown sensor_type {r['sensor_type']!r} (allowed: {', '.join(SENSOR_TYPES)})"
    lo, hi = LIMITS.get(r["sensor_type"], (-1e9, 1e9))
    if not lo <= r["value"] <= hi:
        return f"{r['sensor_type']} value {r['value']} outside [{lo}, {hi}]"
    if not (85 <= r["lon"] <= 100 and 20 <= r["lat"] <= 30):
        return "location outside the North-East region"
    return None


def store_and_apply(eng, readings: list[dict]) -> int:
    """Persist readings and push them into the engine. Returns how many feed the risk model."""
    now = datetime.now().isoformat(timespec="seconds"); used = 0
    for r in readings:
        db.x("INSERT INTO readings(sensor_id, sensor_type, lon, lat, value, unit, ts, received_at, simulated) "
             "VALUES(?,?,?,?,?,?,?,?,?)", (r["sensor_id"], r["sensor_type"], r["lon"], r["lat"], r["value"], r.get("unit", ""),
                                            r.get("ts") or now, now, int(r["simulated"])))
        db.x("UPDATE sensors SET last_seen=?, last_value=? WHERE sensor_id=?", (now, r["value"], r["sensor_id"]))
        used += eng.add_reading(r["sensor_type"], r["sensor_id"], r["lon"], r["lat"], r["value"], r.get("ts"), r["simulated"])
    return used


def restore_sensors(eng):
    """After a restart, replay the last 24 h of REAL sensor readings into the engine (simulated ones are not replayed)."""
    cut = (datetime.now() - timedelta(hours=SENSOR_TTL_H)).isoformat(timespec="seconds")
    rows = db.q("SELECT * FROM readings WHERE simulated=0 AND received_at >= ? ORDER BY id", (cut,))
    for r in rows:
        eng.add_reading(r["sensor_type"], r["sensor_id"], r["lon"], r["lat"], r["value"], r["ts"], False)
    return len(rows)


class Recomputer:
    """Coalesces recompute requests: waits `debounce_s` after the first request, then runs once for all of them."""

    def __init__(self, fn, debounce_s: float = 0.3):
        self.fn, self.debounce_s = fn, debounce_s
        self._ev, self._lock, self._reasons = threading.Event(), threading.Lock(), []
        self.runs = 0; self._stop = False
        threading.Thread(target=self._loop, daemon=True, name="recompute-worker").start()

    def request(self, reason: str):
        with self._lock:
            self._reasons.append(reason)
        self._ev.set()

    def close(self):
        self._stop = True; self._ev.set()

    def _loop(self):
        while True:
            self._ev.wait()
            if self._stop:
                return
            time.sleep(self.debounce_s)
            with self._lock:
                rs, self._reasons = self._reasons, []
                self._ev.clear()
            if not rs:
                continue
            try:
                self.fn(", ".join(dict.fromkeys(rs)))
                self.runs += 1
            except Exception:
                log.exception("debounced recompute failed")


# ------------------------------------------------------------------ simulated storm feed
SIM_GAUGES = {"SIM-GAUGE-GANGTOK": (88.61, 27.33), "SIM-GAUGE-MANGAN": (88.53, 27.51), "SIM-GAUGE-KALIMPONG": (88.47, 27.06)}
SIM_PROBES = {"SIM-SM-GANGTOK": (88.62, 27.32)}
SIM_FEED_S = 5.0     # default; read from LEWS_SIM_FEED_S when the feed starts


class SimFeed:
    """When the `sim_feed` setting is on: every SIM_FEED_S seconds each simulated gauge reports a rolling 24 h total
    that climbs by `step` mm per report up to `sim_feed_mm` (an accelerated storm, so the demo escalates in about a
    minute), and the simulated probe's soil moisture climbs 0.30 -> 0.45 m3/m3. Turning it off removes the
    simulated sensors. Everything is labelled simulated."""

    def __init__(self, state: dict, request_recompute):
        global SIM_FEED_S
        SIM_FEED_S = float(os.getenv("LEWS_SIM_FEED_S", str(SIM_FEED_S)))
        self.state, self.request = state, request_recompute
        self.k = 0
        self.stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True, name="sim-feed").start()

    def close(self):
        self.stop.set()

    def tick(self):
        on = bool(db.get_setting("sim_feed", False)); eng = self.state.get("engine")
        if eng is None:
            return
        if not on:
            if self.k:
                self.k = 0; eng.drop_sensors(simulated_only=True); self.request("simulated sensor feed off")
            return
        peak = float(db.get_setting("sim_feed_mm", 150)); step = max(peak / 10, 1.0)
        self.k += 1
        mm = min(peak, step * self.k)
        sm = min(0.45, 0.30 + 0.015 * self.k)
        ts = datetime.now().isoformat(timespec="seconds")
        rs = [{"sensor_id": s, "sensor_type": "rain_mm_24h", "lon": lo, "lat": la, "value": mm, "unit": "mm", "ts": ts,
               "simulated": True} for s, (lo, la) in SIM_GAUGES.items()]
        rs += [{"sensor_id": s, "sensor_type": "soil_moisture", "lon": lo, "lat": la, "value": sm, "unit": "m3/m3", "ts": ts,
                "simulated": True} for s, (lo, la) in SIM_PROBES.items()]
        store_and_apply(eng, rs)
        self.request("simulated sensor feed")

    def _loop(self):
        while not self.stop.wait(SIM_FEED_S):
            try:
                self.tick()
            except Exception:
                log.exception("sim feed tick failed")
