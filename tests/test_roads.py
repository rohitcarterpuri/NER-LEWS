"""Officer road reports (DECISIONS D45): blocked/clear overrides change routing, expire, and are ignored in replay."""
import os, sys
from datetime import datetime, timedelta
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from backend.app import db
    db.DB_PATH = tmp_path_factory.mktemp("db_roads") / "test.db"; db._conn = None
    os.environ.update(LEWS_TICK_S="3600", LEWS_LIVE="0", LEWS_LOGIN_LIMIT="1000")
    from fastapi.testclient import TestClient
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def tok(c, u):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": u + "123"}).json()["token"]}


def _clean(c, A):
    for o in c.get("/api/roads/overrides").json()["overrides"]:
        c.delete(f"/api/roads/overrides/{o['eid']}", headers=A)
    c.post("/api/simulate/reset", headers=A); c.post("/api/live", headers=A)


def test_nearest_segment(client):
    e = client.get("/api/roads/nearest?lat=27.33&lon=88.61").json()      # Gangtok
    assert e["eid"] >= 0 and e["distance_m"] <= 500 and e["geometry"]["type"] == "LineString"
    assert client.get("/api/roads/nearest?lat=26.0&lon=92.0").status_code == 404   # Assam: outside the pilot network


def test_reported_block_reroutes_and_permissions(client):
    A, O = tok(client, "admin"), tok(client, "officer"); _clean(client, A)
    hub = next(h for h in client.get("/api/connectivity").json()["hubs"] if h["status"] == "CONNECTED" and h["base_route"])
    cs = hub["base_route"]["coordinates"]; k = len(cs) // 2
    e = client.get(f"/api/roads/nearest?lon={(cs[k][0] + cs[k + 1][0]) / 2}&lat={(cs[k][1] + cs[k + 1][1]) / 2}").json()
    body = {"eid": e["eid"], "status": "blocked", "reason": "debris across the road"}
    assert client.post("/api/roads/overrides", json=body, headers=tok(client, "citizen")).status_code == 403
    r = client.post("/api/roads/overrides", json=body, headers=O).json()
    after = next(h for h in r["connectivity"]["hubs"] if h["hub"] == hub["hub"])
    assert r["connectivity"]["reported_blocked"] == 1 and r["connectivity"]["reports_simulated"] is True
    assert after["status"] != "CONNECTED" or after["current_km"] > hub["current_km"]
    ov = client.get("/api/roads").json()["overrides"]
    assert [o["eid"] for o in ov] == [e["eid"]] and ov[0]["created_by"] == "officer" and ov[0]["simulated"] is True
    gj = client.get("/api/roads.geojson?min_level=2").json()
    assert any(f["properties"]["eid"] == e["eid"] and f["properties"]["officer_report"] == "blocked" for f in gj["features"])
    assert client.delete(f"/api/roads/overrides/{e['eid']}", headers=O).json()["connectivity"]["reported_blocked"] == 0
    back = next(h for h in client.get("/api/connectivity").json()["hubs"] if h["hub"] == hub["hub"])
    assert back["status"] == hub["status"] and back["current_km"] == hub["current_km"]


def test_reported_clear_lifts_model_block(client):
    A = tok(client, "admin"); _clean(client, A)
    client.post("/api/simulate", json={"target": "nh10", "mm_per_day": 250, "days": 3}, headers=A)
    roads = client.get("/api/roads").json()
    before = client.get("/api/connectivity").json()["edges_blocked"]
    eid = next(i for i, lv in enumerate(roads["level"]) if lv >= roads["block_level"])
    r = client.post("/api/roads/overrides", json={"eid": eid, "status": "clear", "reason": "JCB cleared it", "simulated": False}, headers=A).json()
    assert r["connectivity"]["edges_blocked"] < before and r["connectivity"]["reported_clear"] == 1
    assert r["segment"]["model_blocked"] is True       # the model still says High; the officer report wins for routing
    _clean(client, A)


def test_replay_ignores_and_expiry(client):
    from backend.app import db
    A = tok(client, "admin"); _clean(client, A)
    e = client.get("/api/roads/nearest?lat=27.33&lon=88.61").json()
    client.post("/api/roads/overrides", json={"eid": e["eid"], "status": "blocked"}, headers=A)
    client.post("/api/replay", json={"day": "2010-08-19"}, headers=A)
    r = client.get("/api/roads/overrides").json()
    assert r["applied"] is False and r["overrides"] == []
    client.post("/api/live", headers=A)
    assert len(client.get("/api/roads/overrides").json()["overrides"]) == 1
    past = (datetime.now() - timedelta(minutes=1)).isoformat(timespec="seconds")
    db.x("UPDATE road_overrides SET expires_at=? WHERE eid=?", (past, e["eid"]))
    client.post("/api/live", headers=A)                # any recompute drops expired reports
    assert client.get("/api/roads/overrides").json()["overrides"] == []
    _clean(client, A)
