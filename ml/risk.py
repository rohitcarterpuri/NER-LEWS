"""Dynamic landslide risk = static susceptibility x rainfall trigger x soil-moisture modifier.

LHASA-style logic (Kirschbaum & Stanley 2018): rainfall is judged *relative to the local climate*
(percentile of antecedent rainfall at that pixel), then combined with susceptibility.

  trigger   = max over windows w in {1,3,7,14} of percentile(R_w | pixel history 2005-2024)
  trig_f    = clip((trigger - T0) / (T1 - T0), 0, 1)
  sm_f      = 1 + SM_GAIN * (saturation - 0.5)            (heuristic, saturation in [0, 1])
  score     = susceptibility_rank ** 0.5 * trig_f * sm_f  (clipped to [0, 1])
  level     = Low / Moderate / High / Severe by score thresholds

T0/T1 and level thresholds live in PARAMS and are calibrated on non-Sikkim training events only
(see ml/calibrate_trigger.py); defaults below are the pre-calibration starting point.
"""
from __future__ import annotations
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
import numpy as np

LEVELS = ["Low", "Moderate", "High", "Severe"]
WINDOWS = (1, 3, 7, 14)
PARAMS_FILE = Path(__file__).resolve().parents[1] / "data" / "processed" / "risk_params.json"


@dataclass
class RiskParams:
    t0: float = 0.80            # trigger percentile where rain starts to matter
    t1: float = 0.995           # trigger percentile where rain factor saturates
    sm_gain: float = 0.3        # +/-15 % from soil saturation
    thresholds: list = field(default_factory=lambda: [0.25, 0.5, 0.75])  # Moderate, High, Severe
    note: str = "defaults (uncalibrated)"

    @classmethod
    def load(cls) -> "RiskParams":
        if PARAMS_FILE.exists():
            return cls(**json.loads(PARAMS_FILE.read_text()))
        return cls()

    def save(self):
        PARAMS_FILE.write_text(json.dumps(asdict(self), indent=2))


def antecedent_windows(daily: np.ndarray) -> dict[int, np.ndarray]:
    """daily: [days, n] most recent day last. Returns {w: sum of last w days}."""
    daily = np.nan_to_num(np.asarray(daily, dtype="float64"))
    return {w: daily[-w:].sum(axis=0) for w in WINDOWS}


def percentile_of(value: np.ndarray, qvals: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Percentile of `value` given per-pixel quantile values.
    value: [n]; qvals: [len(q), n] (monotone per column); returns [n] in [0, 1]."""
    value = np.asarray(value, dtype="float64")
    qvals = np.asarray(qvals, dtype="float64")
    K, n = qvals.shape
    allnan = np.isnan(qvals).all(axis=0)
    x = np.fmax.accumulate(np.nan_to_num(qvals, nan=0.0), axis=0) + np.arange(K)[:, None] * 1e-6  # strictly increasing
    idx = (x <= value[None, :]).sum(axis=0)                       # number of quantile values <= value
    i0 = np.clip(idx - 1, 0, K - 2); i1 = i0 + 1; ar = np.arange(n)
    x0, x1 = x[i0, ar], x[i1, ar]
    t = np.clip((value - x0) / (x1 - x0), 0, 1)
    out = q[i0] + t * (q[i1] - q[i0])
    out = np.where(idx == 0, q[0], np.where(idx >= K, q[-1], out))   # same clamping as np.interp
    return np.where(allnan, np.nan, out)


def trigger_index(windows: dict[int, np.ndarray], tables: dict[int, np.ndarray], q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Max percentile across windows. Returns (trigger [n], dominant window [n])."""
    pcts = np.stack([percentile_of(windows[w], tables[w], q) for w in WINDOWS])
    pcts = np.nan_to_num(pcts, nan=0.0)
    return pcts.max(axis=0), np.array(WINDOWS)[pcts.argmax(axis=0)]


def risk_score(sus_rank, trigger, saturation=None, p: RiskParams | None = None) -> np.ndarray:
    p = p or RiskParams()
    sus_rank = np.clip(np.asarray(sus_rank, dtype="float64"), 0, 1)
    trig_f = np.clip((np.asarray(trigger, dtype="float64") - p.t0) / (p.t1 - p.t0), 0, 1)
    sat = 0.5 if saturation is None else np.clip(np.nan_to_num(np.asarray(saturation, dtype="float64"), nan=0.5), 0, 1)
    sm_f = 1 + p.sm_gain * (sat - 0.5)
    return np.clip(np.sqrt(sus_rank) * trig_f * sm_f, 0, 1)


def risk_level(score, p: RiskParams | None = None) -> np.ndarray:
    """0=Low 1=Moderate 2=High 3=Severe"""
    p = p or RiskParams()
    return np.digitize(np.asarray(score), p.thresholds).astype(int)


def saturation_from_sm(sm, sm_dry=0.15, sm_sat=0.45):
    """Volumetric soil moisture (m3/m3, ERA5 0-7 cm) -> 0..1 saturation (heuristic bounds)."""
    return np.clip((np.asarray(sm, dtype="float64") - sm_dry) / (sm_sat - sm_dry), 0, 1)
