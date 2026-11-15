"""In-memory risk engine: static grids + current rainfall state (+ simulation overlay) -> risk per cell/district."""
from __future__ import annotations
import json, threading, sys
from datetime import date, datetime, timedelta
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from ml.risk import (RiskParams, antecedent_windows, trigger_index, risk_score, risk_level,  # noqa: E402
                     saturation_from_sm, LEVELS, WINDOWS)

PROC = ROOT / "data" / "processed"
NDAYS = 30   # days of rainfall history kept in state (14 needed + headroom)
WB_HILLS = "West Bengal"

# Named simulation targets (lon, lat, radius_km)
SIM_TARGETS = {
    "sikkim": {"label": "All of Sikkim + Darjeeling hills", "states": ["Sikkim", WB_HILLS]},
    "nh10": {"label": "NH10 Teesta valley (Sevoke - Rambi - Teesta Bazaar)", "center": (88.44, 26.96), "radius_km": 8},
    "nh10_rangpo": {"label": "NH10 Rangpo - Singtam", "center": (88.53, 27.20), "radius_km": 8},
    "north_sikkim": {"label": "North Sikkim (Mangan - Chungthang)", "center": (88.55, 27.60), "radius_km": 30},
    "west_sikkim": {"label": "West Sikkim (Gyalshing - Pelling)", "center": (88.25, 27.30), "radius_km": 22},
    "meghalaya": {"label": "Meghalaya (Khasi hills)", "center": (91.75, 25.40), "radius_km": 60},
    "ner": {"label": "Entire NER", "states": None},
}


LIVE_FILE = PROC / "openmeteo_ner_live.json"
LIVE_STALE_H = 6        # older than this -> shown as STALE
LIVE_MAX_AGE_D = 7      # older than this -> ignored (fall back to ERA5 snapshot / proxy)


def parse_live_payload(d: dict, pix_key: list[str]):
    """Live Open-Meteo payload -> (past_rain [days, npix], past_days, sm_today [npix], fc_rain [3, npix], fc_days).
    Past = all days up to and including today; forecast = the days after today. Missing values -> 0 rain / NaN SM."""
    days, ti = d["days"], int(d["today_index"])
    n = len(pix_key)
    rain = np.zeros((len(days), n)); sm = np.full(n, np.nan)
    for i, k in enumerate(pix_key):
        rec = d["points"].get(k)
        if rec:
            rain[:, i] = [0.0 if v is None else v for v in rec["rain"]]
            smv = [v for v in rec["sm"][:ti + 1] if v is not None]
            sm[i] = smv[-1] if smv else np.nan
    return rain[:ti + 1], days[:ti + 1], sm, rain[ti + 1:], days[ti + 1:]


def live_age_hours(fetched_at: str, now: datetime | None = None) -> float:
    return ((now or datetime.now()) - datetime.fromisoformat(fetched_at)).total_seconds() / 3600


def _hav_km(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


class Engine:
    def __init__(self):
        self.lock = threading.RLock()
        self.params = RiskParams.load()
        z = np.load(PROC / "imd_ner.npz")
        self.imd_dates = z["dates"].astype("datetime64[D]"); self.imd = z["rain"]
        land = ~np.isnan(self.imd[-200:]).all(axis=0)
        self.py, self.px = np.where(land)
        self.pix_lat = z["lat"][self.py]; self.pix_lon = z["lon"][self.px]
        self.pix_key = [f"{a:.2f},{b:.2f}" for a, b in zip(self.pix_lat, self.pix_lon)]
        self.npix = len(self.py)
        t = np.load(PROC / "rain_pct.npz"); self.q = t["q"]
        self.tables = {w: t[f"w{w}"][:, self.py, self.px] for w in WINDOWS}
        tree = cKDTree(np.c_[self.pix_lon, self.pix_lat])
        self.grids = {}
        for g, f in (("N", "grid_ner.parquet"), ("S", "grid_sikkim.parquet")):
            df = pd.read_parquet(PROC / f)
            df["pix"] = tree.query(np.c_[df.lon, df.lat])[1]
            df["state"] = df.state.replace({"West Bengal (Darjeeling hills)": WB_HILLS})
            self.grids[g] = df
        self._attach_susceptibility(); self._attach_districts()
        self.forecast = self._load_forecast()
        self.sm_hist = self._load_sm_hist()
        self.sim_cells = {g: np.zeros((NDAYS, len(df))) for g, df in self.grids.items()}; self.sim = None
        self.gauges: list[dict] = []
        self.results: dict = {}
        self.set_live()

    # ------------------------------------------------------------ static data
    def _attach_susceptibility(self):
        f = PROC / "susceptibility.parquet"
        if f.exists():
            s = pd.read_parquet(f).set_index("cell_id")
            for g, df in self.grids.items():
                df["sus_rank"] = df.cell_id.map(s.sus_rank).fillna(0).values
                df["sus_prob"] = df.cell_id.map(s.sus_prob).values
                df["sus_class"] = df.cell_id.map(s.sus_class).fillna("Low").values
            self.sus_source = "XGBoost susceptibility model (ml/train_susceptibility.py)"
            self.shap = s["shap_top"].to_dict() if "shap_top" in s else {}
        else:  # labelled placeholder until the model is trained
            ref = self.grids["N"].slope_mean.sort_values().values
            for df in self.grids.values():
                df["sus_rank"] = np.searchsorted(ref, df.slope_mean.values) / len(ref)
                df["sus_prob"] = np.nan; df["sus_class"] = "n/a"
            self.sus_source = "PLACEHOLDER: slope percentile (model not trained yet)"
            self.shap = {}

    def _attach_districts(self):
        f = PROC / "districts_all.gpkg"
        d = gpd.read_file(f if f.exists() else PROC / "osm" / "districts.gpkg")[["name", "geometry"]]
        for df in self.grids.values():
            pts = gpd.GeoDataFrame(df[["cell_id"]], geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326)
            j = gpd.sjoin(pts, d, predicate="within", how="left").drop_duplicates("cell_id")
            dist = j["name"].values.astype(object)
            miss = pd.isna(dist) & (df.state.values != WB_HILLS)
            if miss.any():   # border cells just outside OSM district polygons -> nearest district
                nn = gpd.sjoin_nearest(pts[miss].to_crs(32646), d.to_crs(32646), how="left").drop_duplicates("cell_id")
                dist[miss] = nn["name"].values
            dist[pd.isna(dist)] = df.state.values[pd.isna(dist)]
            df["district"] = dist

    def _load_forecast(self):
        f = PROC / "openmeteo_ner_forecast.json"
        if not f.exists():
            return None
        d = json.loads(f.read_text())
        if not d["points"]:
            return None
        days = next(iter(d["points"].values()))["time"]
        arr = np.full((len(days), self.npix), np.nan)
        for i, k in enumerate(self.pix_key):
            if k in d["points"]:
                arr[:, i] = [np.nan if v is None else v for v in d["points"][k]["precipitation_sum"]]
        return {"days": days, "rain": arr, "fetched": d["fetched"], "source": "Open-Meteo forecast (ECMWF/GFS blend)"}

    def _load_sm_hist(self):
        f = PROC / "openmeteo_sikkim_hist.json"
        if not f.exists():
            return None
        d = json.loads(f.read_text())["points"]
        if not d:
            return None
        days = np.array(next(iter(d.values()))["time"], dtype="datetime64[D]")
        arr = np.full((len(days), self.npix), np.nan)
        for i, k in enumerate(self.pix_key):
            if k in d:
                arr[:, i] = [np.nan if v is None else v for v in d[k]["soil_moisture_0_to_7cm_mean"]]
        return {"days": days, "sm": arr}

    # ------------------------------------------------------------ rainfall state
    def _imd_window(self, end: np.datetime64):
        i = int(np.searchsorted(self.imd_dates, end))
        rain = self.imd[i - NDAYS + 1:i + 1][:, self.py, self.px]
        return np.nan_to_num(rain), [str(d) for d in self.imd_dates[i - NDAYS + 1:i + 1]]

    def set_live(self):
        """Current conditions, best available source first:
        1. live Open-Meteo forecast-API file (refreshed by the scheduler; past days + 3-day forecast)
        2. ERA5 snapshot via Open-Meteo archive (~6 day latency)
        3. labelled IMD proxy (same calendar dates, 2025)."""
        with self.lock:
            if LIVE_FILE.exists():
                try:
                    d = json.loads(LIVE_FILE.read_text())
                    age = live_age_hours(d["fetched_at"])
                    if len(d["points"]) > 0.8 * self.npix and age <= LIVE_MAX_AGE_D * 24:
                        rain, days, sm, fc, fdays = parse_live_payload(d, self.pix_key)
                        self.base_rain, self.base_days, self.base_sm = rain, list(days), sm
                        self.forecast = {"days": list(fdays), "rain": fc, "fetched": d["fetched_at"],
                                         "source": "Open-Meteo forecast API (weather-model forecast)"}
                        self.scenario = {"mode": "live", "as_of": days[-1], "simulated": False,
                                         "fetched_at": d["fetched_at"], "age_hours": round(age, 1),
                                         "stale": age > LIVE_STALE_H,
                                         "rain_source": "Open-Meteo forecast API: weather-model analysis for the last 13 days "
                                                        f"+ today, fetched {d['fetched_at']}",
                                         "sm_source": "Open-Meteo model soil moisture 3-9 cm (daily mean)"}
                        self.compute(); return
                except Exception as e:  # corrupt / partial file -> fall back
                    import logging; logging.getLogger("engine").warning("live file unusable: %s", e)
            self.forecast = self._load_forecast()
            f = PROC / "openmeteo_ner_recent.json"
            d = json.loads(f.read_text()) if f.exists() else {"points": {}}
            if len(d["points"]) > 0.8 * self.npix:
                k0 = next(iter(d["points"]))
                days = d["points"][k0]["time"][-NDAYS:]
                rain = np.zeros((len(days), self.npix)); sm = np.full(self.npix, np.nan)
                for i, k in enumerate(self.pix_key):
                    p = d["points"].get(k)
                    if p:
                        rain[:, i] = [v or 0 for v in p["precipitation_sum"][-NDAYS:]]
                        smv = [v for v in p["soil_moisture_0_to_7cm_mean"] if v is not None]
                        sm[i] = smv[-1] if smv else np.nan
                self.base_rain, self.base_days, self.base_sm = rain, days, sm
                self.scenario = {"mode": "live-era5", "as_of": days[-1], "simulated": False, "stale": True,
                                 "fetched_at": d["fetched"] + "T00:00:00",
                                 "age_hours": round(live_age_hours(d["fetched"] + "T00:00:00"), 1),
                                 "rain_source": f"ERA5 reanalysis via Open-Meteo archive (fetched {d['fetched']}, ~6 day latency)",
                                 "sm_source": "ERA5 0-7 cm soil moisture via Open-Meteo"}
            else:
                today = date.today()
                proxy_end = np.datetime64(date(2025, today.month, min(today.day, 28)))
                self.base_rain, self.base_days = self._imd_window(proxy_end)
                self.base_sm = None
                self.scenario = {"mode": "live-proxy", "as_of": str(proxy_end), "simulated": False,
                                 "rain_source": f"OFFLINE PROXY: IMD observed rainfall for the same calendar dates in 2025 "
                                                f"(window ending {proxy_end}); live feed unavailable",
                                 "sm_source": "not available -> neutral soil-moisture factor"}
            self.compute()

    def set_replay(self, day: str):
        with self.lock:
            end = np.datetime64(day)
            if not (self.imd_dates[NDAYS] <= end <= self.imd_dates[-1]):
                raise ValueError(f"replay date must be between {self.imd_dates[NDAYS]} and {self.imd_dates[-1]}")
            self.base_rain, self.base_days = self._imd_window(end)
            self.base_sm = None; sm_note = "not available -> neutral"
            if self.sm_hist is not None and self.sm_hist["days"][0] <= end <= self.sm_hist["days"][-1]:
                i = int(np.searchsorted(self.sm_hist["days"], end))
                self.base_sm = self.sm_hist["sm"][i]
                sm_note = f"ERA5 via Open-Meteo for {int((~np.isnan(self.base_sm)).sum())} Sikkim pixels; neutral elsewhere"
            self.scenario = {"mode": "replay", "as_of": day, "simulated": False,
                             "rain_source": f"IMD 0.25 deg observed daily rainfall (replay of {day})", "sm_source": sm_note}
            self.compute()

    def cell_weights(self, target, lon=None, lat=None, radius_km=None):
        """Per-cell weight (0..1) of a simulated rain storm: full inside 0.7*R, linear taper to 0 at 1.3*R."""
        out = {}
        t = SIM_TARGETS.get(target, {})
        for g, df in self.grids.items():
            if target != "custom" and "states" in t:
                out[g] = np.ones(len(df)) if t["states"] is None else df.state.isin(t["states"]).values.astype(float)
                continue
            c, r = ((lon, lat), radius_km or 20) if target == "custom" else (t["center"], t["radius_km"])
            d = _hav_km(df.lon.values, df.lat.values, c[0], c[1])
            out[g] = np.clip((1.3 * r - d) / (0.6 * r), 0, 1)
        return out

    def simulate(self, target="nh10", mm_per_day=120.0, days=3, lon=None, lat=None, radius_km=None):
        with self.lock:
            w = self.cell_weights(target, lon, lat, radius_km)
            days = int(max(1, min(days, 14)))
            for g in self.grids:
                self.sim_cells[g][:] = 0
                self.sim_cells[g][-days:] = float(mm_per_day) * w[g][None, :]
            self.sim = {"target": target, "label": SIM_TARGETS.get(target, {}).get("label", "Custom area"),
                        "mm_per_day": float(mm_per_day), "days": days, "n_cells": {g: int((w[g] > 0).sum()) for g in w},
                        "lon": lon, "lat": lat, "radius_km": radius_km}
            self.compute()

    def clear_sim(self):
        with self.lock:
            for a in self.sim_cells.values():
                a[:] = 0
            self.sim = None; self.gauges = []
            self.compute()

    def add_gauge(self, lon, lat, mm, sensor_id, simulated):
        """Gauge 24h rainfall applies to cells within 10 km (full) tapering to 0 at 20 km."""
        with self.lock:
            self.gauges.append({"lon": lon, "lat": lat, "mm": float(mm), "sensor_id": sensor_id, "simulated": simulated})

    # ------------------------------------------------------------ risk
    def cell_rain(self, g):
        """[days, cells] daily rain for grid g = base (per pixel) + simulation (per cell) + gauges."""
        df = self.grids[g]
        rain = self.base_rain[:, df.pix.values] + self.sim_cells[g][-len(self.base_rain):]
        for ga in self.gauges:
            d = _hav_km(df.lon.values, df.lat.values, ga["lon"], ga["lat"])
            w = np.clip((20 - d) / 10, 0, 1)
            rain[-1] = np.maximum(rain[-1], ga["mm"] * w)
        return rain

    def _state_for(self, g, rain):
        df = self.grids[g]; pix = df.pix.values
        win = antecedent_windows(rain)
        trig, dom = trigger_index(win, {w: self.tables[w][:, pix] for w in WINDOWS}, self.q)
        sat = saturation_from_sm(self.base_sm[pix]) if self.base_sm is not None else np.full(len(df), np.nan)
        n = min(14, len(rain), len(self.base_rain))
        extra = np.clip(rain[-n:] - self.base_rain[-n:, pix], 0, None).sum(axis=0) if len(rain) == len(self.base_rain) else 0 * trig
        # heuristic: simulated/gauge extra rain wets the soil (documented in DECISIONS.md)
        bump = np.clip(extra / 300.0, 0, 0.6)
        sat = np.where(extra > 0, np.minimum(1, np.where(np.isnan(sat), 0.5, sat) + bump), sat)
        return {"win": win, "trig": trig, "dom": dom, "sat": sat}

    def compute(self):
        with self.lock:
            out, states, proj = {}, {}, {}
            for g, df in self.grids.items():
                rain = self.cell_rain(g)
                st = self._state_for(g, rain); states[g] = st
                score = risk_score(df.sus_rank.values, st["trig"], st["sat"], self.params)
                out[g] = {"score": score, "level": risk_level(score, self.params)}
                if self.forecast is not None and self.scenario["mode"].startswith("live"):
                    fc = np.nan_to_num(self.forecast["rain"][-7:][:3])[:, df.pix.values]
                    st2 = self._state_for(g, np.vstack([rain, fc]))
                    proj[g] = risk_level(risk_score(df.sus_rank.values, st2["trig"], st["sat"], self.params), self.params)
            self.results, self.cell_state = out, states
            self.projection = proj or None
            self.computed_at = datetime.now().isoformat(timespec="seconds")
            self.districts = self._district_rollup()
            return out

    def _district_rollup(self):
        rows = {}
        for g in ("N", "S"):       # S (finer) overrides N for pilot districts
            df = self.grids[g]; lev = self.results[g]["level"]; sc = self.results[g]["score"]
            for dist, idx in df.groupby("district").indices.items():
                l = lev[idx]; n = len(idx)
                need = max(2, int(np.ceil(0.02 * n)))
                dlev = 0
                for L in (3, 2, 1):
                    if (l >= L).sum() >= need:
                        dlev = L; break
                proj = None
                if self.projection is not None:
                    pl = self.projection[g][idx]
                    proj = next((L for L in (3, 2, 1) if (pl >= L).sum() >= need), 0)
                rows[dist] = {"district": dist, "state": df.state.iloc[idx[0]], "grid": g, "n_cells": int(n),
                              "level": int(dlev), "level_name": LEVELS[dlev],
                              "n_high": int((l >= 2).sum()), "n_severe": int((l >= 3).sum()),
                              "max_score": round(float(sc[idx].max()), 3), "mean_score": round(float(sc[idx].mean()), 3),
                              "projected_level": proj,
                              "lon": float(df.lon.iloc[idx].mean()), "lat": float(df.lat.iloc[idx].mean())}
        return rows

    # ------------------------------------------------------------ queries
    def cell_detail(self, cell_id):
        g = cell_id.split("_")[0]
        df = self.grids[g]
        hit = df.index[df.cell_id == cell_id]
        if not len(hit):
            return None
        i = int(hit[0]); row = df.iloc[i]; p = int(row.pix)
        st = self.cell_state[g]
        rain = self.cell_rain(g)[:, i]; sim_series = self.sim_cells[g][-14:, i]
        feats = {k: (None if pd.isna(v) else round(float(v), 4)) for k, v in row.items()
                 if k not in ("cell_id", "state", "district", "sus_class", "pix")}
        fc = None
        if self.forecast is not None:
            fc = {"days": self.forecast["days"][-7:], "rain": [None if np.isnan(v) else round(float(v), 1)
                                                               for v in self.forecast["rain"][-7:, p]],
                  "source": self.forecast["source"], "fetched": self.forecast["fetched"]}
        shap = self.shap.get(cell_id)
        return {
            "cell_id": cell_id, "lon": row.lon, "lat": row.lat, "state": row.state, "district": row.district,
            "susceptibility": {"rank": round(float(row.sus_rank), 3), "class": row.sus_class,
                               "prob": None if pd.isna(row.sus_prob) else round(float(row.sus_prob), 3),
                               "source": self.sus_source,
                               "shap_top": json.loads(shap) if isinstance(shap, str) else None},
            "dynamic": {"score": round(float(self.results[g]["score"][i]), 3),
                        "level": int(self.results[g]["level"][i]), "level_name": LEVELS[int(self.results[g]["level"][i])],
                        "trigger_pct": round(float(st["trig"][i]), 4),
                        "dominant_window_days": int(st["dom"][i]),
                        "antecedent_mm": {f"{w}d": round(float(st["win"][w][i]), 1) for w in WINDOWS},
                        "soil_saturation": None if np.isnan(st["sat"][i]) else round(float(st["sat"][i]), 2),
                        "pct_thresholds_mm": {f"{w}d": {"p95": round(float(np.interp(0.95, self.q, self.tables[w][:, p])), 1),
                                                         "p99": round(float(np.interp(0.99, self.q, self.tables[w][:, p])), 1)}
                                              for w in WINDOWS}},
            "rain_series": {"days": self.base_days[-14:], "mm": [round(float(v), 1) for v in rain[-14:]],
                            "simulated_mm": [round(float(v), 1) for v in sim_series]},
            "forecast": fc, "features": feats, "scenario": self.scenario, "simulation": self.sim,
        }

    def summary(self):
        lv = {g: np.bincount(self.results[g]["level"], minlength=4).tolist() for g in self.results}
        return {"computed_at": self.computed_at, "scenario": self.scenario, "simulation": self.sim,
                "simulated": self.sim is not None or any(g["simulated"] for g in self.gauges),
                "level_counts": lv, "levels": LEVELS, "susceptibility_source": self.sus_source,
                "params": self.params.__dict__, "forecast_available": self.forecast is not None,
                "sim_targets": {k: v["label"] for k, v in SIM_TARGETS.items()}}
