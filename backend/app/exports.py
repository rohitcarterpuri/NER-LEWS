"""GIS / spreadsheet exports. Every export carries the scenario, computation time and a `simulated` flag so a
downloaded file can never be mistaken for observed conditions when a simulation was active."""
from __future__ import annotations
import csv, io, json
from datetime import datetime
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from .engine import LEVELS, SIM_TARGETS

router = APIRouter(prefix="/api/export", tags=["exports"])
STATE: dict = {}          # injected by main.py (engine, network)
HALF = {"N": 0.025, "S": 0.01}


def _meta():
    eng = STATE["engine"]
    simulated = eng.sim is not None or any(g["simulated"] for g in eng.gauges)
    return {"generated_at": datetime.now().isoformat(timespec="seconds"), "computed_at": eng.computed_at,
            "scenario_mode": eng.scenario["mode"], "as_of": eng.scenario.get("as_of"),
            "rain_source": eng.scenario.get("rain_source"), "simulated": simulated,
            "simulation": eng.sim, "levels": LEVELS, "system": "NER Landslide Early Warning System (prototype)"}


def _csv(rows: list[dict], name: str):
    m = _meta()
    buf = io.StringIO()
    buf.write(f"# {m['system']} | generated {m['generated_at']} | scenario {m['scenario_mode']} as of {m['as_of']} | "
              f"SIMULATED={m['simulated']}\n")
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) + ["simulated"])
        w.writeheader()
        for r in rows:
            w.writerow({**r, "simulated": m["simulated"]})
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}_{stamp}.csv"'})


def _cells(grid: str, min_level: int):
    eng = STATE["engine"]
    if grid not in eng.grids:
        raise HTTPException(404, "grid must be N or S")
    df, r = eng.grids[grid], eng.results[grid]
    for i, row in enumerate(df.itertuples()):
        lv = int(r["level"][i])
        if lv < min_level:
            continue
        yield row, lv, float(r["score"][i])


@router.get("/risk.geojson")
def risk_geojson(grid: str = "N", min_level: int = 0):
    h = HALF.get(grid, 0.025); feats = []
    for row, lv, sc in _cells(grid, min_level):
        x, y = row.lon, row.lat
        feats.append({"type": "Feature", "properties": {
            "cell_id": row.cell_id, "state": row.state, "district": row.district, "risk_level": LEVELS[lv],
            "risk_score": round(sc, 3), "susceptibility_rank": round(float(row.sus_rank), 3), "susceptibility_class": row.sus_class},
            "geometry": {"type": "Polygon", "coordinates": [[[x - h, y - h], [x + h, y - h], [x + h, y + h], [x - h, y + h], [x - h, y - h]]]}})
    body = {"type": "FeatureCollection", "name": f"ner_landslide_risk_{grid}", "metadata": _meta(), "features": feats}
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    return Response(json.dumps(body), media_type="application/geo+json",
                    headers={"Content-Disposition": f'attachment; filename="risk_{grid}_{stamp}.geojson"'})


@router.get("/risk.csv")
def risk_csv(grid: str = "N", min_level: int = 0):
    rows = [{"cell_id": row.cell_id, "lon": row.lon, "lat": row.lat, "state": row.state, "district": row.district,
             "risk_level": LEVELS[lv], "risk_score": round(sc, 3), "susceptibility_rank": round(float(row.sus_rank), 3)}
            for row, lv, sc in _cells(grid, min_level)]
    return _csv(rows, f"risk_{grid}")


@router.get("/districts.csv")
def districts_csv():
    rows = [{k: d[k] for k in ("district", "state", "level_name", "n_high", "n_severe", "n_cells", "max_score", "mean_score")}
            | {"projected_level_3d": None if d["projected_level"] is None else LEVELS[d["projected_level"]]}
            for d in sorted(STATE["engine"].districts.values(), key=lambda d: (-d["level"], -d["max_score"]))]
    return _csv(rows, "districts")


@router.get("/villages.csv")
def villages_csv():
    if "network" not in STATE:
        raise HTTPException(503, "road network unavailable")
    t = STATE["network"].priority_table(limit=10_000)["rows"]
    rows = [{k: r.get(k) for k in ("name", "place", "district", "lon", "lat", "pop", "pop_estimated", "risk_level_name",
                                   "risk_score", "cut_off", "detour_pct", "hosp_km_now", "priority")} for r in t]
    return _csv(rows, "village_priority")


@router.get("/meta")
def meta():
    return _meta() | {"sim_targets": {k: v["label"] for k, v in SIM_TARGETS.items()}}
