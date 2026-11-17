"""Real-time path tests: sensors, hourly nowcast, IMERG satellite floor, call budget, debounced recompute + SSE.
No network: every remote response is faked."""
import json, os, sys, time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "pipeline"))
import fetch_openmeteo as fo  # noqa: E402
import fetch_imerg as fi  # noqa: E402


def test_weather_refresh_fetches_a_fresh_nowcast(monkeypatch):
    """After a full refresh the old nowcast is ignored, so a new one is fetched at once (no hour-long gap)."""
    from backend.app import live
    calls = []
    monkeypatch.setattr(live, "ENABLED", True)
    monkeypatch.setattr(fo, "fetch_live", lambda log=None: calls.append("weather") or {"ok": True, "fetched_at": "t"})
    monkeypatch.setattr(fo, "fetch_nowcast", lambda log=None: calls.append("nowcast") or {"ok": True, "fetched_at": "t"})
    live.refresh_live({}, lambda reason: None)
    assert calls == ["weather", "nowcast"]
    calls.clear()
    monkeypatch.setattr(fo, "fetch_live", lambda log=None: calls.append("weather") or {"ok": False, "error": "offline"})
    live.refresh_live({}, lambda reason: None)
    assert calls == ["weather"]                                   # a failed refresh does not spend nowcast calls


def test_jwt_secret_is_random_and_persisted(tmp_path, monkeypatch):
    from backend.app import auth, db
    monkeypatch.delenv("LEWS_SECRET", raising=False)
    monkeypatch.setattr(db, "ROOT", tmp_path)
    s1 = auth._secret(); s2 = auth._secret()
    assert s1 == s2 and len(s1) >= 32 and (tmp_path / "data" / ".secret").read_text() == s1 and "change-me" not in s1
    monkeypatch.setenv("LEWS_SECRET", "x" * 40)
    assert auth._secret() == "x" * 40


# ------------------------------------------------------------------ engine (one instance, fake live file)
@pytest.fixture(scope="module")
def eng(tmp_path_factory):
    import backend.app.engine as E
    tmp = tmp_path_factory.mktemp("rt")
    old = (E.LIVE_FILE, E.NOWCAST_FILE, E.IMERG_FILE)
    E.LIVE_FILE, E.NOWCAST_FILE, E.IMERG_FILE = tmp / "live.json", tmp / "nowcast.json", tmp / "imerg.json"
    e = E.Engine()
    today = date.today()
    payload = {"fetched_at": (datetime.now() - timedelta(minutes=30)).isoformat(timespec="seconds"), "today_index": 13,
               "days": [str(today - timedelta(days=13 - i)) for i in range(17)],
               "points": {k: {"rain": [2.0] * 17, "sm": [0.30] * 17} for k in e.pix_key}}
    E.LIVE_FILE.write_text(json.dumps(payload)); e.set_live()
    assert e.scenario["mode"] == "live"
    yield e
    E.LIVE_FILE, E.NOWCAST_FILE, E.IMERG_FILE = old


def _cell(e, lon, lat, g="S"):
    df = e.grids[g]
    return int(np.argmin((df.lon.values - lon) ** 2 + (df.lat.values - lat) ** 2))


def test_rain_increments_sum_and_expire(eng):
    eng.drop_sensors(simulated_only=False)
    old = (datetime.now() - timedelta(hours=30)).isoformat(timespec="seconds")
    assert eng.add_reading("rain_mm", "TB1", 88.61, 27.33, 40, old, False)        # expired: outside 24 h
    for _ in range(3):
        eng.add_reading("rain_mm", "TB1", 88.61, 27.33, 25, None, False)
    s = {x["sensor_id"]: x for x in eng.active_sensors()}
    assert s["TB1"]["value"] == pytest.approx(75) and s["TB1"]["kind"] == "rain24h_mm"
    assert not eng.add_reading("tilt_deg", "TILT1", 88.61, 27.33, 3.0)             # stored elsewhere, not in model


def test_gauge_raises_today_rain_and_risk_locally(eng):
    eng.drop_sensors(simulated_only=False); eng.compute()
    i = _cell(eng, 88.61, 27.33); far = _cell(eng, 88.20, 27.10)
    before = eng.results["S"]["score"].copy()
    eng.add_reading("rain_mm_24h", "G1", 88.61, 27.33, 250, None, False); eng.compute()
    assert eng.cell_rain("S")[-1, i] == pytest.approx(250)
    assert eng.results["S"]["score"][i] > before[i]
    assert eng.results["S"]["score"][far] == pytest.approx(before[far])          # > 20 km away: unchanged
    assert not eng.is_simulated()
    eng.add_reading("rain_mm_24h", "SIMG", 88.20, 27.10, 10, None, True); eng.compute()
    assert eng.is_simulated() and eng.summary()["realtime"]["sensors"]["simulated"] == 1
    eng.drop_sensors(simulated_only=True); eng.compute()
    assert not eng.is_simulated() and "G1" in eng.sensors
    eng.drop_sensors(simulated_only=False); eng.compute()


def test_soil_moisture_probe_overrides_saturation(eng):
    i = _cell(eng, 88.61, 27.33)
    eng.add_reading("soil_moisture", "SM1", 88.61, 27.33, 45, None, False)          # 45 % -> 0.45 m3/m3 = saturated
    eng.compute()
    assert eng.cell_state["S"]["sat"][i] == pytest.approx(1.0)
    eng.drop_sensors(simulated_only=False); eng.compute()
    assert eng.cell_state["S"]["sat"][i] == pytest.approx(0.5)                      # model 0.30 -> 0.5


def test_real_sensors_ignored_in_replay(eng):
    eng.add_reading("rain_mm_24h", "G2", 88.61, 27.33, 300, None, False)
    eng.set_replay("2010-08-19")
    assert eng.sensor_state == [] and not eng.is_simulated()
    eng.set_live(); assert any(s["sensor_id"] == "G2" for s in eng.sensor_state)
    eng.drop_sensors(simulated_only=False); eng.compute()


def test_nowcast_updates_today_with_nearest_sample_change(eng):
    import backend.app.engine as E
    pts = fo.nowcast_points([tuple(map(float, k.split(","))) for k in eng.pix_key])
    assert 0.15 * eng.npix < len(pts) < 0.4 * eng.npix
    d = {"fetched_at": datetime.now().isoformat(timespec="seconds"), "day": str(date.today()), "hour": "10:00",
         "points": {f"{a:.2f},{b:.2f}": {"today_mm": 2.0, "last1h_mm": 0, "last3h_mm": 0, "last24h_mm": 2} for a, b in pts}}
    k0 = f"{pts[0][0]:.2f},{pts[0][1]:.2f}"; d["points"][k0]["today_mm"] = 52.0      # +50 mm at one sample
    E.NOWCAST_FILE.write_text(json.dumps(d)); eng.load_nowcast()
    ov = eng.overlay_status()["nowcast"]
    assert ov["used"] and ov["n_points"] == len(pts)
    i0 = eng.pix_key.index(k0)
    assert eng.eff_rain[-1, i0] == pytest.approx(52.0)
    users = np.where(eng.nowcast["sample_idx"] == i0)[0]
    assert len(users) >= 1 and np.allclose(eng.eff_rain[-1, users], 52.0)          # 2 (full refresh) + 50 change
    assert eng.eff_rain[-2, i0] == pytest.approx(2.0)                                 # past days untouched
    d["fetched_at"] = (datetime.now() - timedelta(hours=2)).isoformat(timespec="seconds")  # older than live file
    E.NOWCAST_FILE.write_text(json.dumps(d)); eng.load_nowcast()
    assert not eng.overlay_status()["nowcast"]["used"] and eng.eff_rain[-1, i0] == pytest.approx(2.0)
    E.NOWCAST_FILE.unlink(); eng.load_nowcast()


def test_imerg_is_a_floor_and_expires(eng):
    import backend.app.engine as E
    k = eng.pix_key[10]
    end = datetime.now(timezone.utc) - timedelta(hours=4.5)
    d = {"fetched_at": datetime.now().isoformat(timespec="seconds"), "end_utc": end.isoformat(), "halfhours": 48,
         "points": {k: 90.0, eng.pix_key[11]: 0.5}}
    E.IMERG_FILE.write_text(json.dumps(d)); eng.load_imerg()
    assert eng.overlay_status()["imerg"]["used"]
    assert eng.eff_rain[-1, 10] == pytest.approx(90.0) and eng.eff_rain[-1, 11] == pytest.approx(2.0)   # floor only
    d["end_utc"] = (datetime.now(timezone.utc) - timedelta(hours=40)).isoformat()
    E.IMERG_FILE.write_text(json.dumps(d)); eng.load_imerg()
    assert not eng.overlay_status()["imerg"]["used"] and eng.eff_rain[-1, 10] == pytest.approx(2.0)
    E.IMERG_FILE.unlink(); eng.load_imerg()


# ------------------------------------------------------------------ Open-Meteo nowcast + call budget
def fake_hourly(now, rate=1.0):
    t0 = datetime(now.year, now.month, now.day) - timedelta(days=1)
    hours = [(t0 + timedelta(hours=h)).strftime("%Y-%m-%dT%H:00") for h in range(72)]
    return {"hourly": {"time": hours, "precipitation": [rate] * 72}}


def test_parse_nowcast_point():
    now = datetime(2026, 11, 16, 10, 20)
    r = fo.parse_nowcast_point(fake_hourly(now, 2.0), now)
    assert r["today_mm"] == 48.0 and r["last1h_mm"] == 2.0 and r["last3h_mm"] == 6.0 and r["last24h_mm"] == 48.0


def test_fetch_nowcast_and_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(fo, "NOWCAST_FILE", tmp_path / "nc.json")
    monkeypatch.setattr(fo, "QUOTA_FILE", tmp_path / "quota.json")
    now = datetime(2026, 11, 16, 10, 0)
    pts = [(27.0 + 0.5 * i, 88.0) for i in range(6)]
    monkeypatch.setattr(fo, "get", lambda url, p, tag, use_cache=True, timeout=0: [fake_hourly(now) for _ in p["latitude"].split(",")])
    r = fo.fetch_nowcast(points=pts, size=4, pause=0, now=now, log=lambda m: None)
    assert r["ok"] and r["points"] == 6
    d = json.loads((tmp_path / "nc.json").read_text())
    assert d["day"] == "2026-11-16" and d["points"]["27.00,88.00"]["today_mm"] == 24.0
    assert fo.quota_used() == pytest.approx(6.0)                                     # 1 unit per location (3 days)
    monkeypatch.setattr(fo, "DAILY_BUDGET", 8.0)
    r2 = fo.fetch_nowcast(points=pts, size=4, pause=0, now=now, log=lambda m: None)
    assert not r2["ok"] and "budget" in r2["error"]


def test_call_weight():
    assert fo.call_weight(565, 17, 2) == pytest.approx(565 * 17 / 14)
    assert fo.call_weight(10, 3, 1) == 10


# ------------------------------------------------------------------ IMERG
LISTING = """<a href="3B-HHR-E.MS.MRG.3IMERG.20261116-S000000-E002959.0000.V07C.HDF5">x</a>
<a href="3B-HHR-E.MS.MRG.3IMERG.20261116-S000000-E002959.0000.V07C.HDF5.xml">x</a>
<a href="3B-HHR-E.MS.MRG.3IMERG.20261116-S003000-E005959.0030.V07C.HDF5">y</a>"""


def test_parse_listing():
    f = fi.parse_listing(LISTING)
    assert len(f) == 2 and f[0][0] == datetime(2026, 11, 16, 0, 30, tzinfo=timezone.utc) and f[1][1].endswith("0030.V07C.HDF5")


def test_parse_ascii_both_prefix_styles():
    txt = "Dataset: x.HDF5\nprecipitation[0][0], 1.0, 2.0, -9999.9\nprecipitation.precipitation[0][1], 0, 4, 6\n"
    a = fi.parse_ascii(txt, (2, 3))
    assert a[0, 1] == 2.0 and np.isnan(a[0, 2]) and a[1, 2] == 6.0
    with pytest.raises(ValueError):
        fi.parse_ascii("<html>login</html>", (2, 3))


def test_index_and_pixel_means():
    box = fi.imerg_index(88.0 - 0.125, 88.25 + 0.125, 27.0 - 0.125, 27.0 + 0.125)
    i0, i1, j0, j1 = box
    assert -179.95 + 0.1 * i0 < 87.875 + 0.1 and -89.95 + 0.1 * j0 < 26.875 + 0.1
    g = np.ones((i1 - i0 + 1, j1 - j0 + 1)); g[:3] = 10.0          # western cells wetter
    v = fi.pixel_means(g, box, [(27.0, 88.0), (27.0, 88.25), (20.0, 70.0)])
    assert v[0] > v[1] >= 1.0 and np.isnan(v[2])


class FakeResp:
    def __init__(self, text, url="https://gpm1.gesdisc.eosdis.nasa.gov/x", status=200):
        self.text, self.url, self.status_code = text, url, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


def test_fetch_imerg_end_to_end_with_fake_session(tmp_path, monkeypatch):
    monkeypatch.setattr(fi, "OUT", tmp_path); monkeypatch.setattr(fi, "IMERG_FILE", tmp_path / "imerg.json")
    now = datetime(2026, 11, 16, 9, 40, tzinfo=timezone.utc)
    t0 = datetime(2026, 11, 15, 0, 0, tzinfo=timezone.utc)
    names = {}
    for h in range(0, 2 * 33):                     # half-hours from 15 Nov 00:00 to 16 Nov 08:30 (end 09:00 -> ~5 h before now)
        s = t0 + timedelta(minutes=30 * h)
        if s + timedelta(minutes=30) > now - timedelta(hours=4, minutes=40):
            break
        names.setdefault(s.date(), []).append(f"3B-HHR-E.MS.MRG.3IMERG.{s:%Y%m%d}-S{s:%H%M%S}-E{s + timedelta(minutes=29, seconds=59):%H%M%S}.0000.V07C.HDF5")
    pixels = [(27.25, 88.5), (27.25, 88.75)]
    box = fi.ner_box(pixels); shape = (box[1] - box[0] + 1, box[3] - box[2] + 1)
    calls = {"dap": 0}

    class S:
        def get(self, url, timeout=0):
            if "/data/" in url:
                doy = int(url.rstrip("/").split("/")[-1])
                d = (datetime(2026, 1, 1) + timedelta(days=doy - 1)).date()
                return FakeResp("\n".join(f'<a href="{n}">' for n in names.get(d, []))) if d in names else FakeResp("", status=404)
            calls["dap"] += 1
            rows = "\n".join(f"precipitation[0][{k}], " + ", ".join(["2.0"] * shape[1]) for k in range(shape[0]))
            return FakeResp("Dataset: x\n" + rows)
    r = fi.fetch_imerg(pixels=pixels, session=S(), now=now, log=lambda m: None, pause=0)
    assert r["ok"], r
    assert r["halfhours"] == 48 and calls["dap"] == 48 and 4 < r["latency_h"] < 6
    d = json.loads((tmp_path / "imerg.json").read_text())
    assert d["points"]["27.25,88.50"] == pytest.approx(48.0)          # 2 mm/h x 24 h
    r2 = fi.fetch_imerg(pixels=pixels, session=S(), now=now, log=lambda m: None, pause=0)
    assert r2["ok"] and calls["dap"] == 48                             # all half-hours cached


def test_imerg_without_credentials_is_disabled(monkeypatch):
    monkeypatch.delenv("EARTHDATA_USERNAME", raising=False); monkeypatch.delenv("EARTHDATA_PASSWORD", raising=False)
    monkeypatch.setattr(fi, "credentials", lambda: None)
    r = fi.fetch_imerg(pixels=[(27.25, 88.5)])
    assert not r["ok"] and "credentials" in r["error"] and not fi.enabled()


def test_earthdata_session_keeps_auth_only_for_urs():
    import requests
    s = fi.EarthdataSession(("u", "p"))

    def check(src, dst):
        resp = requests.Response(); resp.request = requests.Request("GET", src).prepare()
        req = requests.Request("GET", dst, headers={"Authorization": "Basic x"}).prepare()
        s.rebuild_auth(req, resp)
        return "Authorization" in req.headers
    assert check("https://gpm1.gesdisc.eosdis.nasa.gov/a", "https://urs.earthdata.nasa.gov/oauth")
    assert not check("https://gpm1.gesdisc.eosdis.nasa.gov/a", "https://evil.example.com/")


# ------------------------------------------------------------------ API: sensor keys, debounced recompute, SSE
@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from backend.app import db
    db.DB_PATH = tmp_path_factory.mktemp("db3") / "test.db"; db._conn = None
    os.environ.update(LEWS_TICK_S="3600", LEWS_LIVE="0", LEWS_LOGIN_LIMIT="1000", LEWS_SIM_FEED_S="3600")
    from fastapi.testclient import TestClient
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def tok(c, u):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": u + "123"}).json()["token"]}


def wait_version(c, v0, timeout=10):
    t = time.time()
    while time.time() - t < timeout:
        h = c.get("/api/health").json()["realtime"]
        if h["risk_version"] > v0:
            return h
        time.sleep(0.1)
    raise AssertionError("no recompute")


def test_sensor_key_ingest_triggers_instant_recompute(client):
    O = tok(client, "officer")
    assert client.post("/api/sensors", json={"sensor_id": "RG-GANGTOK-1", "sensor_type": "rain_mm", "lon": 88.61, "lat": 27.33},
                       headers=tok(client, "citizen")).status_code == 403
    reg = client.post("/api/sensors", json={"sensor_id": "RG-GANGTOK-1", "name": "Gangtok gauge", "sensor_type": "rain_mm",
                                            "lon": 88.61, "lat": 27.33}, headers=O).json()
    key = reg["api_key"]; assert key.startswith("lews_")
    assert client.post("/api/ingest/readings", json=[{"value": 5}], headers={"X-Sensor-Key": "nope"}).status_code == 401
    assert client.post("/api/ingest/readings", json=[{"value": 5}]).status_code == 401
    assert client.post("/api/ingest/readings", json=[{"sensor_id": "OTHER", "value": 5}],
                       headers={"X-Sensor-Key": key}).status_code == 403
    assert client.post("/api/ingest/readings", json=[{"value": 9999}], headers={"X-Sensor-Key": key}).status_code == 400
    v0 = client.get("/api/health").json()["realtime"]["risk_version"]
    t = time.time()
    r = client.post("/api/ingest/readings", json=[{"value": 120}, {"value": 80}], headers={"X-Sensor-Key": key}).json()
    assert r["used_in_risk"] == 2 and r["recompute"] == "queued"
    h = wait_version(client, v0)
    assert time.time() - t < 5 and "RG-GANGTOK-1" in h["last_recompute"]["reason"]
    s = {x["sensor_id"]: x for x in client.get("/api/sensors").json()["sensors"]}
    g = s["RG-GANGTOK-1"]
    assert g["registered"] and not g["simulated"] and g["in_model"] and g["current"]["value"] == pytest.approx(200)
    assert "key_hash" not in g
    body = client.get("/api/alerts/stream?last_id=999999&once=1").text
    risk = [json.loads(l[6:]) for l in body.splitlines() if l.startswith("data: ")]
    assert "event: risk" in body and risk[-1]["version"] >= h["risk_version"]


def test_officer_manual_post_defaults_to_simulated(client):
    r = client.post("/api/ingest/readings", headers=tok(client, "officer"), json=[
        {"sensor_id": "MANUAL-1", "sensor_type": "rain_mm_24h", "lon": 88.3, "lat": 27.2, "value": 60}]).json()
    assert r["used_in_risk"] == 1
    s ={x["sensor_id"]: x for x in client.get("/api/sensors").json()["sensors"]}
    assert s["MANUAL-1"]["simulated"] is True and not s["MANUAL-1"]["registered"]
    client.post("/api/simulate/reset", headers=tok(client, "admin"))


def test_sim_storm_feed_escalates_and_clears(client):
    from backend.app.main import STATE
    from backend.app import db
    feed = STATE["sim_feed"]
    client.post("/api/sim-feed", json={"enabled": True, "mm": 300}, headers=tok(client, "officer"))
    for _ in range(10):
        feed.tick()
    eng = STATE["engine"]
    sims = {s["sensor_id"]: s for s in eng.active_sensors() if s["simulated"]}
    assert sims["SIM-GAUGE-GANGTOK"]["value"] == pytest.approx(300) and sims["SIM-SM-GANGTOK"]["value"] == pytest.approx(0.45)
    time.sleep(1.0)
    m = client.get("/api/meta").json()["summary"]
    assert m["simulated"] is True and m["realtime"]["sensors"]["simulated"] >= 4
    assert db.q("SELECT COUNT(*) n FROM readings WHERE simulated=1", one=True)["n"] >= 40
    client.post("/api/sim-feed", json={"enabled": False}, headers=tok(client, "officer"))
    feed.tick(); time.sleep(1.0)
    assert not any(s["simulated"] for s in eng.active_sensors())


def test_realtime_status_endpoint(client):
    r = client.get("/api/realtime").json()
    assert set(r["feeds"]) >= {"weather", "nowcast", "imerg", "openmeteo_quota"}
    assert r["feeds"]["openmeteo_quota"]["daily_budget"] > 0 and "sensors" in r["overlays"]
    assert client.post("/api/realtime/refresh/bogus", headers=tok(client, "officer")).status_code == 404


def test_refresh_all_orders_feeds(client, monkeypatch):
    """'Refresh all': weather first (it chains its own nowcast), a standalone nowcast only if weather failed, IMERG in
    parallel. Faked feeds: no network, no quota."""
    import threading, time
    from backend.app import live
    calls, done = [], threading.Event()
    for ok in (True, False):
        calls.clear(); done.clear()
        monkeypatch.setattr(live, "imerg_enabled", lambda: True)
        monkeypatch.setattr(live, "refresh_imerg", lambda s, r: calls.append("imerg"))
        monkeypatch.setattr(live, "refresh_live", lambda s, r, ok=ok: calls.append("weather") or {"ok": ok})
        monkeypatch.setattr(live, "refresh_nowcast", lambda s, r: (calls.append("nowcast"), done.set()))
        assert client.post("/api/realtime/refresh/all", headers=tok(client, "citizen")).status_code == 403
        r = client.post("/api/realtime/refresh/all", headers=tok(client, "officer")).json()
        assert r["started"] and set(r["feeds"]) == {"weather", "nowcast", "imerg"}
        if ok:
            time.sleep(0.5)
            assert "nowcast" not in calls and {"weather", "imerg"} <= set(calls)   # refresh_live chains the nowcast itself
        else:
            assert done.wait(3) and calls.index("weather") < calls.index("nowcast")


def test_get_retry_retries_timeouts_but_not_rate_limits(monkeypatch):
    calls = {"n": 0}

    def flaky(url, params, tag, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            raise TimeoutError("read timed out")
        return ["ok"]
    monkeypatch.setattr(fo, "get", flaky)
    assert fo.get_retry("u", {}, "t", wait_s=0) == ["ok"] and calls["n"] == 2

    def limited(url, params, tag, **kw):
        calls["n"] += 1
        raise RuntimeError("RATE_LIMIT daily")
    calls["n"] = 0; monkeypatch.setattr(fo, "get", limited)
    with pytest.raises(RuntimeError):
        fo.get_retry("u", {}, "t", wait_s=0)
    assert calls["n"] == 1
