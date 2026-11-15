"""NER Landslide Early Warning System - FastAPI app (serves API + built PWA)."""
from __future__ import annotations
import json, logging, os, threading, uuid, time
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form, Body
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from apscheduler.schedulers.background import BackgroundScheduler

from . import db, alerts
from .auth import hash_pw, check_pw, make_token, current_user, require
from .engine import Engine, PROC, ROOT, LEVELS, SIM_TARGETS
from .i18n import LANGS, render_all
from .seed import seed

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("lews")
UPLOADS = ROOT / "data" / "uploads"; UPLOADS.mkdir(parents=True, exist_ok=True)
DIST = ROOT / "frontend" / "dist"
WEB = PROC / "web"

app = FastAPI(title="NER Landslide Early Warning System", version="0.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
STATE: dict = {"started": time.time()}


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
def login(b: Login):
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
        "live_weather_feed": bool(eng and eng.scenario["mode"] == "live"),
        "forecast_cached": bool(eng and eng.forecast is not None),
    }
    return {"ok": all(checks[k] for k in ("api", "database", "engine")), "checks": checks,
            "uptime_s": int(time.time() - STATE["started"]), "last_tick": STATE.get("last_tick"),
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


@app.post("/api/live")
def live(user=Depends(require("officer"))):
    STATE["engine"].set_live()
    return {"summary": STATE["engine"].summary(), "new_alerts": recompute_and_alert("live")}


@app.get("/api/backtest-events")
def backtest_events():
    f = PROC / "backtest_events.json"
    return json.loads(f.read_text()) if f.exists() else []


# ------------------------------------------------------------------ alerts
@app.get("/api/alerts")
def list_alerts(limit: int = 50):
    rows = db.q("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        r["messages"] = json.loads(r["messages"]); r["scenario"] = json.loads(r["scenario"] or "{}")
        r["level_name"] = LEVELS[r["level"]]
    return rows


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
