"""(1) Calibrate rainfall-trigger parameters on NON-pilot NER events, (2) backtest on the Sikkim pilot.

Calibration (training data only, pilot excluded):
  events  = NASA GLC events 2007-2016 outside Sikkim/Darjeeling hills, location accuracy <= 25 km
  controls= same IMD pixels, random Apr-Oct days 2007-2016, >= 4 days from any event at that pixel
  score   = sqrt(sus_rank) * trig_f * sm_f (sm neutral: no soil-moisture history outside Sikkim)
  thresholds chosen so that ordinary monsoon control days are flagged Moderate <= 15 %, High <= 5 %, Severe <= 1 %
  (alert-fatigue constraint fixed a priori); t0 chosen from a small grid to maximise POD at High.

Backtest (Sikkim + Darjeeling-Kalimpong hills, never used in training or calibration):
  every day 2007-01-01..2016-12-31, risk per 0.02 deg cell -> district level (same rule as the live system)
  alert-day = district level >= High.  Alert episodes = runs of consecutive alert days per district.
  hit  = event whose district had an alert on day d or d-1.   miss = otherwise.
  false alarm episode = episode with no GLC event in that district during it or the next day.
  Baselines: rain-only rule (any pixel in district >= 99th pct, any window), and no-susceptibility variant.
Caveat: GLC under-reports (esp. small/remote slides) -> false alarms are an UPPER bound.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "ml"))
from ml.risk import RiskParams, percentile_of, risk_score, risk_level, saturation_from_sm, WINDOWS, LEVELS  # noqa: E402
from plotstyle import plt, SERIES, STATUS, MUTED, INK2  # noqa: E402

PROC = ROOT / "data" / "processed"; RES = ROOT / "docs" / "results"
PILOT = ["Sikkim", "West Bengal (Darjeeling hills)"]
WB_HILLS = "Darjeeling-Kalimpong hills (WB)"
RNG = np.random.default_rng(7)


def load_cube():
    z = np.load(PROC / "imd_ner.npz")
    rain = z["rain"]; dates = z["dates"].astype("datetime64[D]")
    land = ~np.isnan(rain[-200:]).all(axis=0); py, px = np.where(land)
    r = np.nan_to_num(rain[:, py, px]).astype("float32")
    c = np.cumsum(r, axis=0, dtype="float64")
    win = {}
    for w in WINDOWS:
        a = c.copy(); a[w:] = c[w:] - c[:-w]; win[w] = a.astype("float32")
    t = np.load(PROC / "rain_pct.npz")
    tables = {w: t[f"w{w}"][:, py, px] for w in WINDOWS}
    return dates, z["lat"][py], z["lon"][px], win, tables, t["q"]


def trig_for(tidx, pidx, win, tables, q):
    """trigger percentile (max over windows) for (day index, pixel index) pairs."""
    out = np.zeros(len(tidx))
    for w in WINDOWS:
        out = np.maximum(out, np.nan_to_num(percentile_of(win[w][tidx, pidx], tables[w][:, pidx], q)))
    return out


def nearest_pix(lon, lat, plon, plat):
    from scipy.spatial import cKDTree
    return cKDTree(np.c_[plon, plat]).query(np.c_[lon, lat])[1]


def skill(ev_level, ctl_level, L):
    pod = float((ev_level >= L).mean()); pofd = float((ctl_level >= L).mean())
    return pod, pofd, pod - pofd


# ------------------------------------------------------------------ calibration
def calibrate(dates, plat, plon, win, tables, q):
    ev = gpd.read_file(PROC / "glc_events_ner.gpkg")
    ev = ev[~ev.state.isin(PILOT) & ev.location_accuracy.isin(["exact", "1km", "5km", "10km", "25km"])]
    ev = ev[(ev.date >= "2007-01-01") & (ev.date <= "2016-12-31")].copy()
    ev["day"] = pd.to_datetime(ev.date).dt.normalize().values.astype("datetime64[D]")
    ev["pix"] = nearest_pix(ev.longitude, ev.latitude, plon, plat)
    ner = pd.read_parquet(PROC / "grid_ner.parquet"); sus = pd.read_parquet(PROC / "susceptibility.parquet").set_index("cell_id")
    ner["sus_rank"] = ner.cell_id.map(sus.sus_rank)
    ci = nearest_pix(ev.longitude, ev.latitude, ner.lon.values, ner.lat.values)
    ev["sus"] = ner.sus_rank.values[ci]
    ti = np.searchsorted(dates, ev.day.values)
    # report dates can lag by a day: use max trigger over d-1, d
    ev_trig = np.maximum(trig_for(ti, ev.pix.values, win, tables, q), trig_for(ti - 1, ev.pix.values, win, tables, q))
    # controls: monsoon-season (Apr-Oct) days at the same pixels, away from events
    cand = np.where((dates >= np.datetime64("2007-01-01")) & (dates <= np.datetime64("2016-12-31")))[0]
    months = (dates[cand].astype("datetime64[M]").astype(int) % 12) + 1
    season = cand[(months >= 4) & (months <= 10)]
    allyear = cand
    ctl = {"monsoon": [], "all-year": []}
    for p, s in zip(ev.pix.values, ev.sus.values):
        bad = set()
        for d in ti[ev.pix.values == p]:
            bad.update(range(d - 3, d + 4))
        for name, pool in (("monsoon", season), ("all-year", allyear)):
            pick = RNG.choice(pool, 40, replace=False)
            pick = pick[~np.isin(pick, list(bad))]
            ctl[name] += [(t, p, s) for t in pick]
    ctl_arr = {k: np.array(v) for k, v in ctl.items()}
    ctl_trig = {k: trig_for(v[:, 0].astype(int), v[:, 1].astype(int), win, tables, q) for k, v in ctl_arr.items()}

    # Operational constraint fixed a priori: on ordinary monsoon days, flag Moderate <= 15 %, High <= 5 %,
    # Severe <= 1 % of control days; among t0 values pick the one with the highest POD at High.
    POFD_MAX = {1: 0.15, 2: 0.05, 3: 0.01}
    best = None; grid = []
    cs_sus = ctl_arr["monsoon"][:, 2]
    for t0 in (0.70, 0.75, 0.80, 0.85, 0.90, 0.93, 0.95):
        p = RiskParams(t0=t0)
        es = risk_score(ev.sus.values, ev_trig, None, p)
        cs = risk_score(cs_sus, ctl_trig["monsoon"], None, p)
        th = {}
        for L, mx in POFD_MAX.items():
            cand = [h for h in np.arange(0.02, 0.99, 0.005) if (cs >= h).mean() <= mx]
            th[L] = float(round(cand[0], 3)) if cand else 0.99
        th[2] = max(th[2], th[1] + 0.01); th[3] = max(th[3], th[2] + 0.01)
        pod, pofd = float((es >= th[2]).mean()), float((cs >= th[2]).mean())
        grid.append({"t0": t0, "thresholds": [th[1], th[2], th[3]], "pod_high": pod, "pofd_high": pofd, "tss_high": pod - pofd})
        if best is None or pod > best["pod_high"]:
            best = grid[-1]
    params = RiskParams(t0=best["t0"], t1=0.995, sm_gain=0.3, thresholds=best["thresholds"],
                        note=f"calibrated on {len(ev)} non-pilot GLC events 2007-2016 vs {len(cs_sus)} monsoon control days: "
                             f"max POD at High subject to POFD <= 5 % (Moderate <= 15 %, Severe <= 1 %)")
    params.save()
    # skill summary at chosen params
    es = risk_score(ev.sus.values, ev_trig, None, params); el = risk_level(es, params)
    summ = {"n_events": int(len(ev)), "params": params.__dict__, "best": best, "grid": grid}
    for k in ctl_arr:
        cl = risk_level(risk_score(ctl_arr[k][:, 2], ctl_trig[k], None, params), params)
        summ[k] = {f">={LEVELS[L]}": dict(zip(("pod", "pofd", "tss"), skill(el, cl, L))) for L in (1, 2, 3)}
        summ[k]["n_controls"] = int(len(cl))
    summ["event_trigger_pct"] = {"p25": float(np.percentile(ev_trig, 25)), "median": float(np.median(ev_trig)), "p75": float(np.percentile(ev_trig, 75))}
    summ["control_trigger_pct_monsoon"] = {"median": float(np.median(ctl_trig["monsoon"])), "p90": float(np.percentile(ctl_trig["monsoon"], 90))}

    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    bins = np.linspace(0, 1, 41)
    ax.hist(ctl_trig["monsoon"], bins=bins, density=True, color=SERIES[0], alpha=0.55, label="control days (Apr-Oct)")
    ax.hist(ev_trig, bins=bins, density=True, color=SERIES[1], alpha=0.65, label=f"landslide days (n={len(ev)})")
    ax.axvline(params.t0, color=INK2, lw=1.2, ls="--"); ax.text(params.t0, ax.get_ylim()[1] * 0.92, f" t0={params.t0}", color=INK2, fontsize=9)
    ax.set(xlabel="rain trigger = max percentile of 1/3/7/14-day rainfall vs local IMD history", ylabel="density",
           title="Rain on landslide days vs ordinary monsoon days (training region, non-Sikkim)")
    ax.legend(fontsize=9); fig.savefig(RES / "trigger_calibration.png"); plt.close(fig)
    print("calibration:", json.dumps(best), params.thresholds)
    return params, summ


# ------------------------------------------------------------------ backtest
def backtest(params, dates, plat, plon, win, tables, q):
    sys.path.insert(0, str(ROOT))
    S = pd.read_parquet(PROC / "grid_sikkim.parquet")
    S["state"] = S.state.replace({"West Bengal (Darjeeling hills)": WB_HILLS})
    sus = pd.read_parquet(PROC / "susceptibility.parquet").set_index("cell_id")
    S["sus_rank"] = S.cell_id.map(sus.sus_rank).fillna(0)
    f = PROC / "districts_all.gpkg"
    d = gpd.read_file(f if f.exists() else PROC / "osm" / "districts.gpkg")[["name", "geometry"]]
    pts = gpd.GeoDataFrame(S[["cell_id"]], geometry=gpd.points_from_xy(S.lon, S.lat), crs=4326)
    j = gpd.sjoin(pts, d, predicate="within", how="left").drop_duplicates("cell_id")
    dist = j["name"].values.astype(object)
    miss = pd.isna(dist) & (S.state.values != WB_HILLS)
    if miss.any():
        nn = gpd.sjoin_nearest(pts[miss].to_crs(32646), d.to_crs(32646), how="left").drop_duplicates("cell_id")
        dist[miss] = nn["name"].values
    dist[pd.isna(dist)] = WB_HILLS
    S["district"] = dist
    S["pix"] = nearest_pix(S.lon, S.lat, plon, plat)
    pixs = np.unique(S.pix.values)
    period = np.where((dates >= np.datetime64("2007-01-01")) & (dates <= np.datetime64("2016-12-31")))[0]
    T = len(period)
    # trigger per (day, pixel)
    tt = np.repeat(period, len(pixs)); pp = np.tile(pixs, T)
    trig_pix = trig_for(tt, pp, win, tables, q).reshape(T, len(pixs))
    # soil moisture (ERA5 via Open-Meteo, where cached)
    sat_pix = np.full((T, len(pixs)), np.nan); sm_cov = 0
    f = PROC / "openmeteo_sikkim_hist.json"
    if f.exists():
        dd = json.loads(f.read_text())["points"]
        for k, p in enumerate(pixs):
            key = f"{plat[p]:.2f},{plon[p]:.2f}"
            if key in dd:
                sm_days = np.array(dd[key]["time"], dtype="datetime64[D]")
                v = np.array([np.nan if x is None else x for x in dd[key]["soil_moisture_0_to_7cm_mean"]], dtype=float)
                idx = np.searchsorted(sm_days, dates[period]); ok = (idx < len(sm_days))
                sat_pix[ok, k] = saturation_from_sm(v[idx[ok]]); sm_cov += 1
    col = {p: k for k, p in enumerate(pixs)}
    cidx = np.array([col[p] for p in S.pix.values])

    def levels(use_sus=True, use_sm=True):
        trig = trig_pix[:, cidx]; sat = sat_pix[:, cidx] if use_sm else None
        susr = S.sus_rank.values[None, :] if use_sus else np.full((1, len(S)), 0.64)  # 0.64 ~ median-ish constant
        sc = risk_score(np.broadcast_to(susr, trig.shape), trig, sat, params)
        return risk_level(sc, params)

    districts = sorted(S.district.unique())
    dmask = {dn: (S.district.values == dn) for dn in districts}

    def district_levels(cl):
        out = np.zeros((T, len(districts)), dtype=int)
        for j, dn in enumerate(districts):
            m = dmask[dn]; n = m.sum(); need = max(2, int(np.ceil(0.02 * n)))
            sub = cl[:, m]
            for L in (1, 2, 3):
                out[:, j] = np.where((sub >= L).sum(axis=1) >= need, L, out[:, j])
        return out

    # events in pilot
    ev = gpd.read_file(PROC / "glc_events_ner.gpkg")
    ev = ev[ev.state.isin(PILOT)].copy()
    ev = ev[(ev.date >= "2007-01-01") & (ev.date <= "2016-12-31")]
    ev["day"] = pd.to_datetime(ev.date).dt.normalize().values.astype("datetime64[D]")
    ci = nearest_pix(ev.longitude, ev.latitude, S.lon.values, S.lat.values)
    ev["district"] = S.district.values[ci]; ev["ti"] = np.searchsorted(dates[period], ev.day.values)
    ev = ev.sort_values("day").reset_index(drop=True)

    def evaluate(dl, name):
        alert = dl >= 2
        hits = []
        for _, e in ev.iterrows():
            j = districts.index(e.district); t = int(e.ti)
            hits.append(bool(alert[max(t - 1, 0):t + 1, j].any()))
        # episodes
        n_ep = 0; fa = 0; alert_days = int(alert.sum())
        for j, dn in enumerate(districts):
            a = alert[:, j].astype(int)
            starts = np.where(np.diff(np.r_[0, a]) == 1)[0]; ends = np.where(np.diff(np.r_[a, 0]) == -1)[0]
            ets = ev.ti.values[ev.district.values == dn]
            for s0, e0 in zip(starts, ends):
                n_ep += 1
                if not ((ets >= s0) & (ets <= e0 + 1)).any():
                    fa += 1
        nh = int(sum(hits))
        return {"name": name, "events": int(len(ev)), "hits": nh, "misses": int(len(ev) - nh),
                "pod": nh / max(len(ev), 1), "alert_episodes": n_ep, "false_alarm_episodes": fa,
                "far": fa / max(n_ep, 1), "alert_district_days": alert_days,
                "alert_days_per_district_per_year": alert_days / len(districts) / 10.0}, hits

    full, hits = evaluate(district_levels(levels(True, True)), "Full model (susceptibility x rain x soil moisture)")
    nosm, _ = evaluate(district_levels(levels(True, False)), "Without soil moisture")
    nosus, _ = evaluate(district_levels(levels(False, True)), "Without susceptibility (constant)")
    # rain-only rule baseline: any pixel of district >= 99th pct
    rr = np.zeros((T, len(districts)), dtype=int)
    for j, dn in enumerate(districts):
        ks = np.unique(cidx[dmask[dn]])
        rr[:, j] = np.where((trig_pix[:, ks] >= 0.99).any(axis=1), 2, 0)
    rain_only, _ = evaluate(rr, "Baseline: rain-only rule (any window >= 99th pct)")

    ev["hit"] = hits
    out_events = [{"event_id": int(e.event_id), "date": str(e.day)[:10], "title": e.event_title, "district": e.district,
                   "lon": float(e.longitude), "lat": float(e.latitude), "accuracy": e.location_accuracy,
                   "source": e.source_link, "hit": bool(e.hit)} for e in ev.itertuples()]
    (PROC / "backtest_events.json").write_text(json.dumps(out_events, indent=1, default=str))

    # timeline plot: monsoon seasons, alert days per district + events
    dl = district_levels(levels(True, True))
    fig, ax = plt.subplots(figsize=(11, 3.6))
    yrs = dates[period].astype("datetime64[Y]").astype(int) + 1970
    doy = (dates[period] - dates[period].astype("datetime64[Y]").astype("datetime64[D]")).astype(int)
    xpos = (yrs - 2007) + doy / 366
    any_alert = (dl >= 2).any(axis=1); sev = (dl >= 3).any(axis=1)
    ax.vlines(xpos[any_alert], 0, 1, color=STATUS["High"], lw=0.8, label="High alert (any pilot district)")
    ax.vlines(xpos[sev], 0, 1, color=STATUS["Severe"], lw=0.8, label="Severe alert")
    dv = ev.day.values.astype("datetime64[D]")
    exs = (dv.astype("datetime64[Y]").astype(int) + 1970 - 2007) + (dv - dv.astype("datetime64[Y]").astype("datetime64[D]")).astype(int) / 366
    ax.scatter(exs[ev.hit.values], np.full(ev.hit.sum(), 1.15), marker="v", s=40, color="#0b0b0b", label="GLC event - hit")
    ax.scatter(exs[~ev.hit.values], np.full((~ev.hit).sum(), 1.15), marker="v", s=40, facecolors="none", edgecolors="#0b0b0b", label="GLC event - missed")
    ax.set_xticks(np.arange(10) + 0.5, [str(y) for y in range(2007, 2017)]); ax.set_yticks([]); ax.set_ylim(0, 1.3); ax.set_xlim(0, 10); ax.grid(False)
    for k in range(11):
        ax.axvline(k, color="#e1e0d9", lw=0.6)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=4, fontsize=8.5)
    ax.set_title("Sikkim pilot backtest 2007-2016: daily district alerts vs documented landslides (NASA GLC)")
    fig.savefig(RES / "backtest_timeline.png"); plt.close(fig)
    return {"full": full, "no_soil_moisture": nosm, "no_susceptibility": nosus, "rain_only": rain_only,
            "districts": districts, "soil_moisture_pixels": f"{sm_cov}/{len(pixs)}", "n_cells": int(len(S))}, out_events


def write_md(cal, bt, events):
    L = ["# Rain-trigger calibration and Sikkim backtest (auto-generated by ml/backtest.py)", "",
         "## 1. Calibration (non-pilot NER events only)", "",
         f"Events: {cal['n_events']} NASA GLC events 2007-2016 outside the pilot (accuracy <= 25 km). "
         f"Chosen parameters: t0 = {cal['params']['t0']}, thresholds (Moderate/High/Severe) = {cal['params']['thresholds']}.", "",
         f"Rain trigger on landslide days: median {cal['event_trigger_pct']['median']:.3f} (IQR {cal['event_trigger_pct']['p25']:.3f}-{cal['event_trigger_pct']['p75']:.3f}); "
         f"on monsoon control days: median {cal['control_trigger_pct_monsoon']['median']:.3f}.", "",
         "| Controls | Level | POD (event days flagged) | POFD (control days flagged) | TSS |", "|---|---|---|---|---|"]
    for k in ("monsoon", "all-year"):
        for lv, v in cal[k].items():
            if lv.startswith(">="):
                L.append(f"| {k} (n={cal[k]['n_controls']}) | {lv} | {v['pod']:.3f} | {v['pofd']:.3f} | {v['tss']:.3f} |")
    L += ["", "Note: thresholds were chosen on these same training events (in-sample for the calibration step); the Sikkim backtest below is out-of-sample.", "",
          "## 2. Sikkim + Darjeeling-Kalimpong hills backtest, 2007-2016 (out-of-sample)", "",
          f"{bt['n_cells']} cells, districts: {', '.join(bt['districts'])}. Soil moisture available for {bt['soil_moisture_pixels']} IMD pixels (rest neutral).", "",
          "| Variant | Events | Hits | Misses | POD | Alert episodes | False-alarm episodes | FAR | Alert days / district / year |",
          "|---|---|---|---|---|---|---|---|---|"]
    for k in ("full", "no_soil_moisture", "no_susceptibility", "rain_only"):
        v = bt[k]
        L.append(f"| {v['name']} | {v['events']} | {v['hits']} | {v['misses']} | {v['pod']:.2f} | {v['alert_episodes']} | "
                 f"{v['false_alarm_episodes']} | {v['far']:.2f} | {v['alert_days_per_district_per_year']:.1f} |")
    L += ["", "Hit = alert (district level >= High) in the event's district on the event day or the day before.",
          "FAR = share of alert episodes with no GLC-reported landslide in that district (upper bound: GLC under-reports).", "",
          "### Event-by-event", "", "| Date | Event (GLC title) | District | Location accuracy | Result |", "|---|---|---|---|---|"]
    for e in events:
        L.append(f"| {e['date']} | {e['title']} | {e['district']} | {e['accuracy']} | {'HIT' if e['hit'] else 'miss'} |")
    (RES / "backtest_sikkim.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    dates, plat, plon, win, tables, q = load_cube()
    params, cal = calibrate(dates, plat, plon, win, tables, q)
    bt, events = backtest(params, dates, plat, plon, win, tables, q)
    (PROC / "backtest_metrics.json").write_text(json.dumps({"calibration": cal, "backtest": bt}, indent=2, default=float))
    write_md(cal, bt, events)
    for k in ("full", "no_soil_moisture", "no_susceptibility", "rain_only"):
        v = bt[k]; print(f"{v['name']}: POD {v['pod']:.2f} ({v['hits']}/{v['events']}), FAR {v['far']:.2f}, alert-days/district/yr {v['alert_days_per_district_per_year']:.1f}")
