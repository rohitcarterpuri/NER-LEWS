"""API smoke + offline-sync idempotency + simulate->alert flow (uses a temporary SQLite DB)."""
import os, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from backend.app import db
    db.DB_PATH = tmp_path_factory.mktemp("db") / "test.db"; db._conn = None
    os.environ["LEWS_TICK_S"] = "3600"
    os.environ["LEWS_LIVE"] = "0"          # never hit the network in tests
    os.environ["LEWS_LOGIN_LIMIT"] = "1000"
    from fastapi.testclient import TestClient
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def token(c, u):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": u + "123"}).json()["token"]}


def test_health(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["checks"]["engine"] and h["checks"]["road_network"]


def test_roles(client):
    assert client.post("/api/simulate", json={}).status_code == 401
    assert client.post("/api/simulate", json={}, headers=token(client, "citizen")).status_code == 403


def test_simulation_raises_risk_and_fires_deduplicated_alerts(client):
    H = token(client, "admin")
    client.post("/api/simulate/reset", headers=H)
    before = sum(client.get("/api/risk/S").json()["level"])
    r = client.post("/api/simulate", json={"target": "nh10", "mm_per_day": 200, "days": 3}, headers=H).json()
    after = sum(client.get("/api/risk/S").json()["level"])
    assert after > before and r["new_alerts"], "heavy simulated rain must raise risk and alert"
    assert r["summary"]["simulated"] is True
    r2 = client.post("/api/simulate", json={"target": "nh10", "mm_per_day": 200, "days": 3}, headers=H).json()
    assert r2["new_alerts"] == [], "same situation within cooldown must not re-alert"
    alerts = client.get("/api/alerts").json()
    sim_ids = {a["id"] for a in r["new_alerts"]}       # real live data may also have raised (non-simulated) alerts
    assert all(a["simulated"] == 1 for a in alerts if a["id"] in sim_ids) and "hi" in alerts[0]["messages"]
    conn = client.get("/api/connectivity").json()
    assert conn["edges_blocked"] > 0
    client.post("/api/simulate/reset", headers=H)


def test_offline_report_sync_is_idempotent(client):
    H = token(client, "citizen")
    form = {"client_uuid": "test-uuid-1", "lon": "88.6", "lat": "27.3", "rtype": "landslide", "note": "queued offline"}
    a = client.post("/api/reports", data=form, headers=H).json()
    b = client.post("/api/reports", data=form, headers=H).json()     # retry after flaky network
    assert a["id"] == b["id"] and b["duplicate"] is True and a["status"] == "pending"
    A = token(client, "admin")
    assert client.post(f"/api/reports/{a['id']}/review", json={"decision": "approved"}, headers=A).json()["ok"]
    public = client.get("/api/reports").json()
    assert any(r["client_uuid"] == "test-uuid-1" and r["status"] == "approved" for r in public)


def test_sensor_ingest(client):
    H = token(client, "officer")
    r = client.post("/api/ingest/readings", headers=H, json=[
        {"sensor_id": "T1", "sensor_type": "rain_mm_24h", "lon": 88.61, "lat": 27.33, "value": 50, "unit": "mm"},
        {"sensor_id": "T2", "sensor_type": "tilt_deg", "lon": 88.61, "lat": 27.33, "value": 0.4, "unit": "deg"}]).json()
    assert r["stored"] == 2 and r["used_in_risk"] == 1
    client.post("/api/simulate/reset", headers=token(client, "admin"))
