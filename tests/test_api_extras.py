"""Exports, SSE alert stream, resolve lifecycle, login throttle, risk-at-point, events, security headers."""
import json, os, sys
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    from backend.app import db
    db.DB_PATH = tmp_path_factory.mktemp("db2") / "test.db"; db._conn = None
    os.environ.update(LEWS_TICK_S="3600", LEWS_LIVE="0", LEWS_LOGIN_LIMIT="1000")
    from fastapi.testclient import TestClient
    from backend.app.main import app
    with TestClient(app) as c:
        yield c


def tok(c, u):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": u + "123"}).json()["token"]}


def test_security_headers_and_body_limit(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and "script-src 'self'" in r.headers["content-security-policy"]
    big = client.post("/api/reports", headers={**tok(client, "citizen"), "Content-Length": str(50 * 1024 * 1024)}, content=b"x")
    assert big.status_code == 413


def test_exports_flag_simulation(client):
    A = tok(client, "admin")
    client.post("/api/simulate/reset", headers=A)
    g = client.get("/api/export/risk.geojson?grid=S").json()
    assert g["type"] == "FeatureCollection" and g["metadata"]["simulated"] is False and len(g["features"]) > 1000
    client.post("/api/simulate", json={"target": "nh10", "mm_per_day": 200, "days": 3}, headers=A)
    g2 = client.get("/api/export/risk.geojson?grid=S&min_level=2").json()
    assert g2["metadata"]["simulated"] is True and all(f["properties"]["risk_level"] in ("High", "Severe") for f in g2["features"])
    csv_text = client.get("/api/export/districts.csv").text
    assert csv_text.startswith("#") and "SIMULATED=True" in csv_text.splitlines()[0] and "district" in csv_text.splitlines()[1]
    assert client.get("/api/export/villages.csv").status_code == 200
    assert client.get("/api/export/risk.csv?grid=N").headers["content-type"].startswith("text/csv")


def test_alert_stream_and_resolve(client):
    A = tok(client, "admin")
    client.post("/api/demo/reset", headers=A); A = tok(client, "admin")
    client.post("/api/simulate", json={"target": "nh10", "mm_per_day": 200, "days": 3}, headers=A)
    body = client.get("/api/alerts/stream?last_id=0&once=1").text
    events = [json.loads(l[6:]) for l in body.splitlines() if l.startswith("data: ")]
    assert events and events[0]["level"] >= 2 and "messages" in events[0]
    aid = events[0]["id"]
    assert client.post(f"/api/alerts/{aid}/resolve", headers=tok(client, "officer")).status_code == 403
    assert client.post(f"/api/alerts/{aid}/resolve", headers=A).json()["ok"]
    active = client.get("/api/alerts?status=active").json()
    assert all(a["id"] != aid for a in active)
    resolved = client.get("/api/alerts?status=resolved").json()
    assert resolved[0]["id"] == aid and resolved[0]["status"] == "resolved"
    client.post("/api/simulate/reset", headers=A)


def test_point_and_events(client):
    p = client.get("/api/point?lat=27.33&lon=88.61&lang=hi").json()
    assert p["inside"] and p["cell_id"].startswith("S_") and p["district"] == "Gangtok"
    assert client.get("/api/point?lat=20.0&lon=78.0").json()["inside"] is False
    bt = client.get("/api/backtest-events")
    assert bt.status_code == 200 and len(bt.json()) > 100 and any(e["hit"] for e in bt.json())
    ev = client.get("/api/events").json()
    assert len(ev["events"]) > 400 and {"date", "lat", "lon", "title"} <= set(ev["events"][0])


def test_login_throttle(client):
    from backend.app import main
    old = main.LOGIN_LIMIT; main.LOGIN_LIMIT = 3; main._LOGIN_HITS.clear()
    try:
        codes = [client.post("/api/auth/login", json={"username": "admin", "password": "wrong"}).status_code for _ in range(5)]
        assert codes[:3] == [401, 401, 401] and codes[3] == 429
    finally:
        main.LOGIN_LIMIT = old; main._LOGIN_HITS.clear()
