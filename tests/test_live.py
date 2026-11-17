"""Live-data path tests (no network: Open-Meteo responses are faked)."""
import json, sys
from datetime import datetime, timedelta, date
from pathlib import Path
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "pipeline"))
from backend.app.engine import parse_live_payload, live_age_hours  # noqa: E402
import fetch_openmeteo as fo  # noqa: E402


def fake_response(n_days=17, rain=5.0, sm=0.30):
    d0 = date(2026, 11, 3)
    days = [str(d0 + timedelta(days=i)) for i in range(n_days)]
    hours = [f"{d}T{h:02d}:00" for d in days for h in range(24)]
    return {"daily": {"time": days, "precipitation_sum": [rain] * n_days},
            "hourly": {"time": hours, "soil_moisture_3_to_9cm": [sm] * len(hours)}}


def test_parse_live_point_daily_mean():
    days, rec = fo.parse_live_point(fake_response(sm=0.25))
    assert len(days) == 17 and rec["rain"][0] == 5.0 and rec["sm"][5] == pytest.approx(0.25)


def test_parse_live_payload_split_past_forecast():
    _, rec = fo.parse_live_point(fake_response())
    rec["rain"][13] = 120.0                      # today
    rec["rain"][15] = None                       # missing forecast value
    payload = {"days": [f"d{i}" for i in range(17)], "today_index": 13, "points": {"27.25,88.50": rec}}
    past, pdays, sm, fc, fdays = parse_live_payload(payload, ["27.25,88.50", "26.00,92.00"])
    assert past.shape == (14, 2) and fc.shape == (3, 2)
    assert past[-1, 0] == 120.0 and pdays[-1] == "d13" and fdays == ["d14", "d15", "d16"]
    assert fc[1, 0] == 0.0                       # missing -> 0 mm
    assert past[:, 1].sum() == 0 and np.isnan(sm[1])   # pixel without data -> no rain, unknown soil moisture


def test_live_age_hours():
    now = datetime(2026, 11, 16, 12, 0, 0)
    assert live_age_hours("2026-11-16T09:00:00", now) == pytest.approx(3.0)


def test_fetch_live_writes_only_on_good_coverage(tmp_path, monkeypatch):
    monkeypatch.setattr(fo, "LIVE_FILE", tmp_path / "live.json")
    pts = [(27.0 + i * 0.25, 88.0) for i in range(10)]

    def ok_get(url, params, tag, use_cache=True, timeout=0):
        assert use_cache is False                                   # live data must never come from cache
        return [fake_response() for _ in params["latitude"].split(",")]
    monkeypatch.setattr(fo, "get", ok_get)
    r = fo.fetch_live(points=pts, size=4, pause=0, log=lambda m: None)
    assert r["ok"] and r["points"] == 10
    d = json.loads((tmp_path / "live.json").read_text())
    assert d["today_index"] == 13 and len(d["points"]) == 10

    calls = {"n": 0}

    def flaky_get(url, params, tag, use_cache=True, timeout=0):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("RATE_LIMIT daily")
        return [fake_response(rain=99) for _ in params["latitude"].split(",")]
    monkeypatch.setattr(fo, "get", flaky_get)
    r = fo.fetch_live(points=pts, size=4, pause=0, log=lambda m: None)
    assert not r["ok"] and "RATE_LIMIT" in r["error"]
    d2 = json.loads((tmp_path / "live.json").read_text())
    assert d2["points"] == d["points"]                              # good file untouched by partial refresh


@pytest.mark.needs_data
def test_engine_uses_live_file(tmp_path, monkeypatch):
    """Engine prefers a fresh live file, exposes forecast + freshness, and raises risk for extreme live rain."""
    import backend.app.engine as E
    eng = E.Engine()
    payload = {"fetched_at": datetime.now().isoformat(timespec="seconds"), "today_index": 13,
               "days": [f"2026-11-{i + 3:02d}" for i in range(17)], "points": {}}
    for k in eng.pix_key:
        rain = [0.0] * 17
        if k.startswith("27.25"):
            rain[11:14] = [250.0, 250.0, 250.0]      # extreme 3-day rain at Sikkim-latitude pixels
        payload["points"][k] = {"rain": rain, "sm": [0.4] * 17}
    f = tmp_path / "live.json"; f.write_text(json.dumps(payload))
    monkeypatch.setattr(E, "LIVE_FILE", f)
    eng.set_live()
    assert eng.scenario["mode"] == "live" and eng.scenario["stale"] is False
    assert eng.forecast is not None and eng.forecast["rain"].shape[0] == 3 and eng.projection is not None
    assert len(eng.projection_days["S"]) == 3 and (eng.projection_days["S"][-1] == eng.projection["S"]).all()
    assert eng.results["S"]["level"].max() >= 2

    payload["fetched_at"] = (datetime.now() - timedelta(days=10)).isoformat(timespec="seconds")
    f.write_text(json.dumps(payload)); eng.set_live()
    assert eng.scenario["mode"] != "live"           # too old -> falls back to ERA5 snapshot / proxy
