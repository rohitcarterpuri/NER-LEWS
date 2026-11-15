"""NER Landslide Early Warning System - FastAPI app (serves API + built PWA)."""
from __future__ import annotations
import asyncio, json, logging, os, threading, uuid, time
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Body, Request
from fastapi.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from apscheduler.schedulers.background import BackgroundScheduler

from . import db, alerts
from . import live as live_feed
from .auth import hash_pw, check_pw, make_token, current_user, require
from .engine import Engine, PROC, ROOT, LEVELS, SIM_TARGETS
from .i18n import LANGS, render_all
from .seed import seed
from . import exports
from .i18n import ADVICE, LEVEL_NAMES

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("lews")
UPLOADS = ROOT / "data" / "uploads"; UPLOADS.mkdir(parents=True, exist_ok=True)
DIST = ROOT / "frontend" / "dist"
WEB = PROC / "web"

app = FastAPI(title="NER Landslide Early Warning System", version="0.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
STATE: dict = {"started": time.time()}
exports.STATE = STATE
app.include_router(exports.router)
MAX_BODY = int(os.getenv("LEWS_MAX_BODY_BYTES", str(10 * 1024 * 1024)))

# CSP: no inline/remote scripts. MUI/emotion needs inline styles; MapLibre needs blob: workers/images;
# OSM tiles only load when the user switches the online basemap on.
CSP = ("default-src 'self'; script-src 'self'; worker-src 'self' blob:; child-src 'self' blob:; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://tile.openstreetmap.org; "
       "font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")


class SecurityMiddleware:
    """Pure-ASGI middleware (not BaseHTTPMiddleware): body-size limit, security headers, 500 -> error_id.
    Pure ASGI matters for the SSE stream: BaseHTTPMiddleware wraps `receive`, which stops
    request.is_disconnected() from ever firing, so closed browser tabs would leak polling loops."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        cl = dict(scope.get("headers") or []).get(b"content-length")
        if cl is not None:
            try:
                too_big = int(cl) > MAX_BODY
            except ValueError:
                return await JSONResponse({"detail": "invalid Content-Length"}, status_code=400)(scope, receive, send)
            if too_big:
                return await JSONResponse({"detail": f"request body too large (max {MAX_BODY} bytes)"},
                                          status_code=413)(scope, receive, send)
        started = False

        async def send_wrapper(msg):
            nonlocal started
            if msg["type"] == "http.response.start":
                started = True
                h = MutableHeaders(scope=msg)
                for k, v in (("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                             ("Referrer-Policy", "strict-origin-when-cross-origin"), ("Content-Security-Policy", CSP)):
                    if k not in h:
                        h[k] = v
            await send(msg)
        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            eid = uuid.uuid4().hex[:12]
            log.exception("unhandled error [%s] %s %s", eid, scope.get("method"), scope.get("path"))
            if started:
                raise
            await JSONResponse({"detail": "internal server error", "error_id": eid}, status_code=500)(scope, receive, send_wrapper)


app.add_middleware(SecurityMiddleware)


# simple in-memory login throttle: N attempts per minute per client IP
_LOGIN_HITS: dict = defaultdict(deque)
LOGIN_LIMIT, LOGIN_WINDOW_S = int(os.getenv("LEWS_LOGIN_LIMIT", "10")), 60


def _login_throttle(request: Request):
    ip = request.client.host if request.client else "?"
    q = _LOGIN_HITS[ip]; now = time.time()
    while q and now - q[0] > LOGIN_WINDOW_S:
        q.popleft()
    if len(q) >= LOGIN_LIMIT:
        raise HTTPException(429, "too many login attempts, try again in a minute", headers={"Retry-After": "60"})
    q.append(now)


_recompute_lock = threading.Lock()


def recompute_and_alert(reason: str):
    """Serialised: scheduler ticks and API-triggered recomputes must not interleave."""
    with _recompute_lock:
        eng = STATE["engine"]; eng.compute()
        if "network" in STATE:
            STATE["network"].update()
        simulated = eng.sim is not None or any(g["simulated"] for g in eng.gauges)
        new = alerts.evaluate(eng.districts, eng.scenario | {"reason": reason, "simulation": eng.sim}, simulated)
        log.info("recompute (%s): %s new alerts", reason, len(new))
        return new


@app.on_event("startup")
def startup():
    db.conn()
    if not db.q("SELECT 1 FROM users LIMIT 1"):
        seed()
    t = time.time(); STATE["engine"] = Engine(); log.info("engine ready in %.1fs", time.time() - t)
    try:
        from .network import Network
        t = time.time(); STATE["network"] = Network(STATE["engine"]); log.info("network ready in %.1fs", time.time() - t)
        if not (WEB / "roads_sikkim.geojson").exists():
            STATE["network"].write_static_geojson(WEB / "roads_sikkim.geojson")
    except Exception as e:  # network is optional for the core risk demo
        log.exception("road network unavailable: %s", e); STATE["network_error"] = str(e)
    recompute_and_alert("startup")
    sch = BackgroundScheduler(daemon=True)
    sch.add_job(scheduled_tick, "interval", seconds=int(os.getenv("LEWS_TICK_S", "120")), id="tick")
    if live_feed.ENABLED:
        sch.add_job(lambda: live_feed.refresh_live(STATE, recompute_and_alert), "interval", minutes=live_feed.REFRESH_MIN,
                    id="live_refresh")
        threading.Thread(target=live_feed.refresh_live, args=(STATE, recompute_and_alert), daemon=True,
                         name="live-refresh-startup").start()
    sch.start(); STATE["scheduler"] = sch


def scheduled_tick():
    """Periodic job: ingest simulated gauge feed (if enabled) and re-evaluate risk + alerts."""
    try:
        if db.get_setting("sim_feed", False):
            eng = STATE["engine"]
            mm = float(db.get_setting("sim_feed_mm", 80))
            for sid, (lo, la) in {"SIM-GAUGE-GANGTOK": (88.61, 27.33), "SIM-GAUGE-MANGAN": (88.53, 27.51)}.items():
                db.x("INSERT INTO readings(sensor_id, sensor_type, lon, lat, value, unit, ts, received_at, simulated) "
                     "VALUES(?,?,?,?,?,?,?,?,1)", (sid, "rain_mm_24h", lo, la, mm, "mm", datetime.now().isoformat(), datetime.now().isoformat()))
                eng.add_gauge(lo, la, mm, sid, True)
        recompute_and_alert("scheduled tick")
        STATE["last_tick"] = datetime.now().isoformat(timespec="seconds")
    except Exception:
        log.exception("tick failed")


# ------------------------------------------------------------------ auth
class Login(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
def login(b: Login, request: Request):
    _login_throttle(request)
    u = db.q("SELECT * FROM users WHERE username=?", (b.username,), one=True)
    if not u or not check_pw(b.password, u["pw_hash"]):
        raise HTTPException(401, "invalid credentials")
    return {"token": make_token(u), "user": {k: u[k] for k in ("username", "role", "full_name", "district", "lang")}}


@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return user or {"role": "anonymous"}


# ------------------------------------------------------------------ meta / health
@app.get("/api/health")
def health():
    eng = STATE.get("engine")
    checks = {
        "api": True,
        "database": bool(db.q("SELECT 1 AS ok", one=True)),
        "engine": eng is not None,
        "road_network": "network" in STATE,
        "susceptibility_model": bool(eng and not eng.sus_source.startswith("PLACEHOLDER")),
        "frontend_built": (DIST / "index.html").exists(),
        "basemap_layers": (WEB / "states.geojson").exists(),
        "scheduler": "scheduler" in STATE and STATE["scheduler"].running,
        "live_weather_feed": bool(eng and eng.scenario["mode"] == "live" and not eng.scenario.get("stale")),
        "forecast_cached": bool(eng and eng.forecast is not None),
    }
    return {"ok": all(checks[k] for k in ("api", "database", "engine")), "checks": checks,
            "live_data": {"mode": eng.scenario["mode"] if eng else None, "as_of": eng.scenario.get("as_of") if eng else None,
                          "fetched_at": eng.scenario.get("fetched_at") if eng else None,
                          "age_hours": eng.scenario.get("age_hours") if eng else None,
                          "refresh_every_min": live_feed.REFRESH_MIN if live_feed.ENABLED else None, **live_feed.STATUS},
            "uptime_s": int(time.time() - STATE["started"]), "sse_clients": STATE.get("sse_clients", 0), "last_tick": STATE.get("last_tick"),
            "network_error": STATE.get("network_error"),
            "counts": {t: db.q(f"SELECT COUNT(*) n FROM {t}", one=True)["n"] for t in ("alerts", "outbox", "reports", "readings", "users")}}


@app.get("/api/meta")
def meta():
    eng = STATE["engine"]
    m = PROC / "model_metrics.json"
    return {"summary": eng.summary(), "languages": LANGS, "levels": LEVELS,
            "model_metrics": json.loads(m.read_text()) if m.exists() else None,
            "alert_settings": alerts.settings(), "sim_feed": bool(db.get_setting("sim_feed", False)),
            "data_sources": [
                {"name": "NASA Global Landslide Catalog (legacy export, 2007-2016)", "use": "training labels, backtest"},
                {"name": "IMD 0.25 deg gridded daily rainfall 2005-2025", "use": "rain climatology, percentiles, replay"},
                {"name": "Copernicus DEM GLO-90", "use": "slope, relief, curvature, aspect, TWI"},
                {"name": "ESA WorldCover 2021", "use": "land-cover fractions"},
                {"name": "OpenStreetMap (Geofabrik NE-India extract)", "use": "roads, settlements, hospitals, districts"},
                {"name": "Open-Meteo (ERA5 archive + forecast)", "use": "soil moisture, recent rain, forecast (when reachable)"},
            ]}


# ------------------------------------------------------------------ risk
@app.get("/api/risk/{grid}")
def risk(grid: str):
    eng = STATE["engine"]
    if grid not in eng.results:
        raise HTTPException(404)
    r = eng.results[grid]
    out = {"grid": grid, "computed_at": eng.computed_at, "scenario": eng.scenario, "simulation": eng.sim,
           "score": [round(float(v), 3) for v in r["score"]], "level": r["level"].tolist(),
           "sus": [round(float(v), 3) for v in eng.grids[grid].sus_rank]}
    if eng.projection is not None:
        out["projected_level"] = eng.projection[grid].tolist()
    return out


@app.get("/api/cell/{cell_id}")
def cell(cell_id: str):
    d = STATE["engine"].cell_detail(cell_id)
    if d is None:
        raise HTTPException(404)
    return d


@app.get("/api/districts")
def districts():
    eng = STATE["engine"]
    rows = sorted(eng.districts.values(), key=lambda d: (-d["level"], -d["max_score"]))
    return {"computed_at": eng.computed_at, "rows": rows}


class SimReq(BaseModel):
    target: str = "nh10"
    mm_per_day: float = Field(120, ge=0, le=600)
    days: int = Field(3, ge=1, le=14)
    lon: float | None = None
    lat: float | None = None
    radius_km: float | None = None


@app.post("/api/simulate")
def simulate(b: SimReq, user=Depends(require("officer"))):
    if b.target not in SIM_TARGETS and b.target != "custom":
        raise HTTPException(400, "unknown target")
    STATE["engine"].simulate(b.target, b.mm_per_day, b.days, b.lon, b.lat, b.radius_km)
    new = recompute_and_alert(f"simulation by {user['username']}")
    return {"summary": STATE["engine"].summary(), "new_alerts": new}


@app.post("/api/simulate/reset")
def sim_reset(user=Depends(require("officer"))):
    STATE["engine"].clear_sim()
    new = recompute_and_alert("simulation cleared")
    return {"summary": STATE["engine"].summary(), "new_alerts": new}


@app.post("/api/replay")
def replay(day: str = Body(..., embed=True), user=Depends(require("officer"))):
    try:
        STATE["engine"].set_replay(day)
    except ValueError as e:
        raise HTTPException(400, str(e))
    new = recompute_and_alert(f"replay {day}")
    return {"summary": STATE["engine"].summary(), "new_alerts": new}


@app.post("/api/live/refresh")
def live_refresh(user=Depends(require("officer"))):
    """Fetch fresh Open-Meteo data now (takes ~3-4 min for all NER pixels because requests are paced)."""
    res = live_feed.refresh_live(STATE, recompute_and_alert)
    return {"result": res, "summary": STATE["engine"].summary()}


@app.get("/api/districts/{name}/history")
def district_history(name: str, days: int = 7):
    from datetime import timedelta
    cutoff = (datetime.now() - timedelta(days=int(days))).isoformat(timespec="seconds")
    rows = db.q("SELECT ts, level, max_score, n_high FROM risk_snapshots WHERE district=? AND ts >= ? ORDER BY ts",
                (name, cutoff))
    return {"district": name, "rows": rows, "note": "one point per live data refresh (simulations/replays excluded)"}


@app.post("/api/live")
def live(user=Depends(require("officer"))):
    STATE["engine"].set_live()
    return {"summary": STATE["engine"].summary(), "new_alerts": recompute_and_alert("live")}


_EVENTS_CACHE: list | None = None


@app.get("/api/events")
def glc_events():
    """All NASA Global Landslide Catalog events (2007-2016) inside the NER study region."""
    global _EVENTS_CACHE
    if _EVENTS_CACHE is None:
        import geopandas as gpd
        ev = gpd.read_file(PROC / "glc_events_ner.gpkg")
        nn = lambda v: None if v is None or (isinstance(v, float) and v != v) else v   # NaN -> null
        _EVENTS_CACHE = [{"event_id": int(r.event_id), "date": str(r.date)[:10], "title": nn(r.event_title),
                          "state": nn(r.state), "accuracy": nn(r.location_accuracy), "trigger": nn(r.landslide_trigger),
                          "size": nn(r.landslide_size),
                          "fatalities": None if r.fatality_count != r.fatality_count else int(r.fatality_count),
                          "source": r.source_link if isinstance(r.source_link, str) else None,
                          "lon": float(r.longitude), "lat": float(r.latitude)} for r in ev.itertuples()]
    return {"source": "NASA Global Landslide Catalog (legacy export, 2007-2016)", "events": _EVENTS_CACHE}


@app.get("/api/point")
def risk_at_point(lat: float, lon: float, lang: str = "en"):
    """'Is my location at risk?' - nearest cell (Sikkim pilot grid if inside it, else NER grid) + advice."""
    import numpy as np
    eng = STATE["engine"]
    best = None
    for g, tol in (("S", 0.015), ("N", 0.04)):
        df = eng.grids[g]
        d2 = (df.lon.values - lon) ** 2 + (df.lat.values - lat) ** 2
        i = int(np.argmin(d2))
        if float(np.sqrt(d2[i])) <= tol:
            best = (g, i); break
    if best is None:
        return {"inside": False, "message": "Location is outside the monitored North-East region."}
    g, i = best
    lv = int(eng.results[g]["level"][i]); lang = lang if lang in LEVEL_NAMES else "en"
    detail = eng.cell_detail(eng.grids[g].cell_id.iloc[i])
    return {"inside": True, "cell_id": detail["cell_id"], "district": detail["district"], "state": detail["state"],
            "level": lv, "level_name": LEVEL_NAMES[lang][lv], "score": detail["dynamic"]["score"],
            "advice": ADVICE[lang][lv] if lv >= 1 else "No elevated landslide risk now.",
            "susceptibility_class": detail["susceptibility"]["class"], "scenario": eng.scenario,
            "simulated": eng.sim is not None}


@app.get("/api/backtest-events")
def backtest_events():
    f = PROC / "backtest_events.json"
    if not f.exists():
        return []
    clean = lambda v: None if isinstance(v, float) and v != v else v      # NaN (e.g. missing source link) -> null
    return [{k: clean(v) for k, v in e.items()} for e in json.loads(f.read_text())]


# ------------------------------------------------------------------ alerts
def _alert_row(r):
    r["messages"] = json.loads(r["messages"]); r["scenario"] = json.loads(r["scenario"] or "{}")
    r["level_name"] = LEVELS[r["level"]]
    r["status"] = ("resolved" if r.get("resolved_at") else "info" if r["kind"] == "clear"
                   else "acknowledged" if r.get("acknowledged_at") else "active")
    return r


@app.get("/api/alerts")
def list_alerts(limit: int = 50, status: str = "all"):
    where = {"all": "", "active": " WHERE resolved_at IS NULL AND kind != 'clear'",
             "resolved": " WHERE resolved_at IS NOT NULL"}.get(status)
    if where is None:
        raise HTTPException(400, "status must be all|active|resolved")
    return [_alert_row(r) for r in db.q(f"SELECT * FROM alerts{where} ORDER BY id DESC LIMIT ?", (limit,))]


SSE_MAX_S = int(os.getenv("LEWS_SSE_MAX_S", "300"))


@app.get("/api/alerts/stream")
async def alert_stream(request: Request, last_id: int | None = None, once: bool = False):
    """Server-Sent Events: pushes each new alert as it is written (polls the DB every 2 s, so it also sees alerts
    created by scheduler threads). Public, like GET /api/alerts. `once=1` returns after one poll (tests)."""
    hdr = request.headers.get("last-event-id")
    if last_id is None and hdr and hdr.isdigit():
        last_id = int(hdr)
    if last_id is None:
        last_id = (await run_in_threadpool(db.q, "SELECT MAX(id) AS m FROM alerts", (), True))["m"] or 0

    async def gen():
        nonlocal last_id
        yield "retry: 3000\n\n"
        idle, t_end = 0, time.time() + SSE_MAX_S      # bounded lifetime; EventSource reconnects with Last-Event-ID
        STATE["sse_clients"] = STATE.get("sse_clients", 0) + 1
        try:
            async for chunk in _poll(t_end):
                yield chunk
        finally:
            STATE["sse_clients"] -= 1

    async def _poll(t_end):
        nonlocal last_id
        idle = 0
        while time.time() < t_end:
            rows = await run_in_threadpool(db.q, "SELECT * FROM alerts WHERE id > ? ORDER BY id", (last_id,))
            for r in rows:
                last_id = r["id"]
                yield f"id: {r['id']}\nevent: alert\ndata: {json.dumps(_alert_row(r), ensure_ascii=False)}\n\n"
            if once or await request.is_disconnected():
                break
            idle += 1
            if idle % 10 == 0:
                yield ": keep-alive\n\n"
            await asyncio.sleep(2)
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/alerts/{aid}/resolve")
def resolve(aid: int, user=Depends(require("admin"))):
    if not db.q("SELECT 1 FROM alerts WHERE id=?", (aid,), one=True):
        raise HTTPException(404, "alert not found")
    now = datetime.now().isoformat(timespec="seconds")
    db.x("UPDATE alerts SET resolved_by=?, resolved_at=?, acknowledged_by=COALESCE(acknowledged_by, ?), "
         "acknowledged_at=COALESCE(acknowledged_at, ?) WHERE id=?", (user["username"], now, user["username"], now, aid))
    return {"ok": True}


@app.post("/api/alerts/{aid}/ack")
def ack(aid: int, user=Depends(require("officer"))):
    db.x("UPDATE alerts SET acknowledged_by=?, acknowledged_at=? WHERE id=?", (user["username"], datetime.now().isoformat(timespec="seconds"), aid))
    return {"ok": True}


@app.get("/api/outbox")
def outbox(limit: int = 50, user=Depends(require("officer"))):
    return db.q("SELECT * FROM outbox ORDER BY id DESC LIMIT ?", (limit,))


@app.get("/api/alert-settings")
def get_alert_settings():
    return alerts.settings()


@app.post("/api/alert-settings")
def set_alert_settings(min_level: int = Body(2), cooldown_min: int = Body(360), user=Depends(require("admin"))):
    db.set_setting("alert_settings", {"min_level": int(min_level), "cooldown_min": int(cooldown_min)})
    return alerts.settings()


@app.get("/api/alert-preview")
def alert_preview(district: str = "Gangtok", level: int = 3):
    return render_all(district, level, datetime.now().strftime("%d-%m %H:%M"))


# ------------------------------------------------------------------ roads / villages
def _net():
    if "network" not in STATE:
        raise HTTPException(503, "road network unavailable: " + STATE.get("network_error", ""))
    return STATE["network"]


@app.get("/api/roads")
def roads():
    """Per-edge risk levels aligned with /data/roads_sikkim.geojson feature ids."""
    return _net().roads_levels()


@app.get("/api/roads.geojson")
def roads_geojson(min_level: int = 2):
    """Full GeoJSON of flagged road segments (for GIS export)."""
    return _net().roads_geojson(min_level)


@app.get("/api/connectivity")
def connectivity():
    return _net().connectivity()


@app.get("/api/route")
def route(src: str = "Gangtok", dst: str = "Siliguri"):
    return _net().route(src, dst)


@app.get("/api/villages/priority")
def villages(limit: int = 50):
    return _net().priority_table(limit)


# ------------------------------------------------------------------ field reports
@app.post("/api/reports")
async def create_report(client_uuid: str = Form(...), lon: float = Form(...), lat: float = Form(...),
                        rtype: str = Form("landslide"), severity: str = Form("unknown"), note: str = Form(""),
                        created_at: str = Form(None), accuracy_m: float = Form(None),
                        photo: UploadFile | None = File(None), user=Depends(require("citizen"))):
    existing = db.q("SELECT id, status FROM reports WHERE client_uuid=?", (client_uuid,), one=True)
    if existing:                                         # idempotent: offline queue may retry
        return {"id": existing["id"], "status": existing["status"], "duplicate": True}
    fname = None
    if photo is not None and photo.filename:
        data = await photo.read()
        if len(data) > 8_000_000:
            raise HTTPException(413, "photo too large")
        fname = f"{uuid.uuid4().hex}.jpg"; (UPLOADS / fname).write_bytes(data)
    status = "approved" if user["role"] in ("officer", "admin") else "pending"
    rid = db.x("INSERT INTO reports(client_uuid, username, role, lon, lat, accuracy_m, rtype, severity, note, photo, created_at, "
               "received_at, status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (client_uuid, user["username"], user["role"], lon, lat, accuracy_m, rtype, severity, note[:2000], fname,
                created_at or datetime.now().isoformat(timespec="seconds"), datetime.now().isoformat(timespec="seconds"), status))
    return {"id": rid, "status": status, "duplicate": False}


@app.get("/api/reports")
def list_reports(status: str | None = None, user=Depends(current_user)):
    role = (user or {}).get("role")
    if role in ("officer", "admin"):
        rows = db.q("SELECT * FROM reports" + (" WHERE status=?" if status else "") + " ORDER BY id DESC", (status,) if status else ())
    else:   # public: only approved reports (+ own)
        rows = db.q("SELECT * FROM reports WHERE status='approved' OR username=? ORDER BY id DESC", ((user or {}).get("username", ""),))
    return rows


@app.post("/api/reports/{rid}/review")
def review(rid: int, decision: str = Body(..., embed=True), user=Depends(require("admin"))):
    if decision not in ("approved", "rejected"):
        raise HTTPException(400)
    db.x("UPDATE reports SET status=?, reviewed_by=?, reviewed_at=? WHERE id=?", (decision, user["username"], datetime.now().isoformat(timespec="seconds"), rid))
    return {"ok": True}


@app.get("/api/uploads/{name}")
def upload(name: str):
    p = (UPLOADS / name).resolve()
    if p.parent != UPLOADS.resolve() or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


# ------------------------------------------------------------------ generic sensor ingestion
class Reading(BaseModel):
    sensor_id: str
    sensor_type: str = Field(..., description="e.g. rain_mm_24h, soil_moisture, tilt_deg, piezometer_kpa")
    lon: float
    lat: float
    value: float
    unit: str = ""
    ts: str | None = None
    simulated: bool = True


@app.post("/api/ingest/readings")
def ingest(readings: list[Reading], user=Depends(require("officer"))):
    eng = STATE["engine"]; used = 0
    for r in readings:
        db.x("INSERT INTO readings(sensor_id, sensor_type, lon, lat, value, unit, ts, received_at, simulated) VALUES(?,?,?,?,?,?,?,?,?)",
             (r.sensor_id, r.sensor_type, r.lon, r.lat, r.value, r.unit, r.ts or datetime.now().isoformat(), datetime.now().isoformat(), int(r.simulated)))
        if r.sensor_type == "rain_mm_24h":
            eng.add_gauge(r.lon, r.lat, r.value, r.sensor_id, r.simulated); used += 1
    new = recompute_and_alert("sensor ingest") if used else []
    return {"stored": len(readings), "used_in_risk": used, "new_alerts": new,
            "note": "only rain_mm_24h currently feeds the risk model; other types are stored for display"}


@app.get("/api/readings")
def readings(limit: int = 100):
    return db.q("SELECT * FROM readings ORDER BY id DESC LIMIT ?", (limit,))


@app.post("/api/sim-feed")
def sim_feed(enabled: bool = Body(..., embed=True), mm: float = Body(80, embed=True), user=Depends(require("officer"))):
    db.set_setting("sim_feed", enabled); db.set_setting("sim_feed_mm", mm)
    return {"sim_feed": enabled, "mm": mm}


# ------------------------------------------------------------------ demo
@app.post("/api/demo/reset")
def demo_reset(user=Depends(require("admin"))):
    db.reset(); seed()
    eng = STATE["engine"]; eng.clear_sim(); eng.set_live()
    recompute_and_alert("demo reset")
    return {"ok": True}


# ------------------------------------------------------------------ static
if WEB.exists():
    app.mount("/data", StaticFiles(directory=WEB), name="web")
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
