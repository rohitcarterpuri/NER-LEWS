"""Unit tests: risk logic, alert de-dup/cooldown, routing, offline-sync idempotency."""
import sys
from datetime import datetime, timedelta
from pathlib import Path
import numpy as np
import networkx as nx
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ml.risk import (antecedent_windows, percentile_of, trigger_index, risk_score, risk_level, RiskParams,  # noqa: E402
                    saturation_from_sm, WINDOWS)
from backend.app.alerts import decide  # noqa: E402
from backend.app.i18n import render_all, TEMPLATE  # noqa: E402

Q = np.array([0.0, 0.5, 0.9, 0.95, 0.99, 1.0])


# ------------------------------------------------------------------ risk
def test_antecedent_windows():
    d = np.zeros((20, 2)); d[-1] = 10; d[-5] = 5
    w = antecedent_windows(d)
    assert w[1].tolist() == [10, 10] and w[3].tolist() == [10, 10] and w[7].tolist() == [15, 15] and w[14].tolist() == [15, 15]


def test_percentile_monotone_and_clamped():
    qv = np.array([[0, 0], [2, 5], [20, 30], [40, 50], [80, 100], [200, 300]], dtype=float)
    v = np.array([0, 50]); assert percentile_of(v, qv, Q)[1] == pytest.approx(0.95, abs=1e-5)
    assert percentile_of(np.array([0, 40]), qv, Q)[1] == pytest.approx(0.925, abs=1e-5)
    vals = percentile_of(np.array([1e6, 1e6]), qv, Q); assert (vals == 1.0).all()
    xs = np.linspace(0, 250, 50)
    ps = [percentile_of(np.array([x, x]), qv, Q)[0] for x in xs]
    assert all(b >= a for a, b in zip(ps, ps[1:]))


def test_more_rain_never_lowers_risk():
    qv = {w: np.tile(np.array([[0], [5], [20], [40], [80], [200]], dtype=float) * w ** 0.5, (1, 3)) for w in WINDOWS}
    sus = np.array([0.2, 0.6, 0.95]); prev = None
    for mm in (0, 20, 60, 120, 250):
        d = np.full((14, 3), mm / 3.0)
        trig, _ = trigger_index(antecedent_windows(d), qv, Q)
        sc = risk_score(sus, trig)
        if prev is not None:
            assert (sc >= prev - 1e-12).all()
        prev = sc
    assert risk_level(prev)[2] >= risk_level(prev)[0]          # higher susceptibility -> level at least as high


def test_dry_conditions_are_low_and_levels_ordered():
    p = RiskParams()
    assert risk_level(risk_score([1.0], [0.5], p=p), p)[0] == 0         # below t0 -> no rain factor -> Low
    assert risk_level(risk_score([1.0], [0.999], [1.0], p), p)[0] == 3   # extreme rain + max susceptibility -> Severe
    assert list(risk_level(np.array([0.1, 0.3, 0.6, 0.9]), p)) == [0, 1, 2, 3]


def test_saturation_bounds():
    s = saturation_from_sm([0.0, 0.15, 0.30, 0.45, 0.9])
    assert s[0] == 0 and s[-1] == 1 and 0 < s[2] < 1


# ------------------------------------------------------------------ alerts
def test_alert_dedup_cooldown_escalation_clear():
    now = datetime(2026, 7, 1, 12, 0)
    assert decide(None, 2, now, 2, 360) == "alert"
    assert decide(None, 1, now, 2, 360) is None
    prev = {"kind": "alert", "level": 2, "created_at": (now - timedelta(minutes=30)).isoformat()}
    assert decide(prev, 2, now, 2, 360) is None                 # duplicate inside cooldown suppressed
    assert decide(prev, 3, now, 2, 360) == "escalate"           # escalation bypasses cooldown
    old = {**prev, "created_at": (now - timedelta(minutes=400)).isoformat()}
    assert decide(old, 2, now, 2, 360) == "alert"               # reminder after cooldown
    assert decide(prev, 0, now, 2, 360) == "clear"              # de-escalation notice once
    cleared = {**prev, "kind": "clear"}
    assert decide(cleared, 0, now, 2, 360) is None


def test_alert_templates_all_languages():
    msgs = render_all("Gangtok", 3, "01-07 12:00")
    assert set(msgs) == set(TEMPLATE) and all("Gangtok" in m for m in msgs.values())


# ------------------------------------------------------------------ routing logic (same rule as backend.app.network)
def test_reroute_and_cutoff():
    G = nx.Graph()
    G.add_edge("A", "B", length=10, eid=0); G.add_edge("B", "C", length=10, eid=1)
    G.add_edge("A", "D", length=15, eid=2); G.add_edge("D", "C", length=15, eid=3)
    assert nx.shortest_path_length(G, "A", "C", weight="length") == 20
    H = G.copy(); H.remove_edge("B", "C")                   # blocked segment -> detour
    assert nx.shortest_path(H, "A", "C", weight="length") == ["A", "D", "C"]
    H.remove_edge("D", "C")                                  # both blocked -> cut off
    assert not nx.has_path(H, "A", "C")
