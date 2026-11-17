"""Sikkim pilot: road risk flags, rerouting, district HQ connectivity and village emergency prioritisation.
Officers can override the model for a road segment ('blocked' = debris seen, 'clear' = seen open); see
DECISIONS.md D45."""
from __future__ import annotations
import json
from datetime import datetime
import numpy as np, pandas as pd, geopandas as gpd, networkx as nx
from scipy.spatial import cKDTree
from shapely.geometry import Point
from .engine import PROC, LEVELS
from . import db

SRES, SLON0, SLAT0 = 0.02, 88.0, 26.85     # Sikkim grid origin/resolution (pipeline/common.py)
BLOCK_LEVEL = 2                            # edges in High/Severe cells are treated as blocked
OVERRIDE_STATUSES = ("blocked", "clear")
NEAREST_MAX_M = 500                        # a map pick further than this from any pilot road is rejected
_s = lambda v: None if v is None or (isinstance(v, float) and np.isnan(v)) else v
POP_DEFAULT = {"city": 50000, "town": 8000, "suburb": 3000, "village": 600, "hamlet": 120}


class Network:
    def __init__(self, engine):
        self.eng = engine
        e = gpd.read_file(PROC / "roads_sikkim_edges.gpkg")
        self.edges = e
        G = nx.Graph()
        for i, r in e.iterrows():
            if G.has_edge(r.u, r.v) and G[r.u][r.v]["length"] <= r.length_m:
                continue
            G.add_edge(r.u, r.v, length=r.length_m, eid=i)
        # keep largest connected component (drop disconnected OSM fragments)
        self.G = G.subgraph(max(nx.connected_components(G), key=len)).copy()
        self.nodes = list(self.G.nodes)
        xy = np.array([[float(c) for c in n.split(",")] for n in self.nodes])
        self.ntree = cKDTree(xy); self.nxy = xy
        # edge -> Sikkim grid rows (sample every ~300 m)
        S = engine.grids["S"]
        key = {(int(round((lo - SLON0 - SRES / 2) / SRES)), int(round((la - SLAT0 - SRES / 2) / SRES))): k
               for k, (lo, la) in enumerate(zip(S.lon, S.lat))}
        self.edge_cells = []
        for g, L in zip(e.geometry, e.length_m):
            n = max(2, int(L / 300) + 1)
            pts = [g.interpolate(t, normalized=True) for t in np.linspace(0, 1, n)]
            cells = {key.get((int((p.x - SLON0) // SRES), int((p.y - SLAT0) // SRES))) for p in pts}
            self.edge_cells.append([c for c in cells if c is not None])
        self.hubs = json.loads((PROC / "hubs.json").read_text())
        for h in self.hubs.values():
            h["node"] = self.nodes[self.ntree.query([h["lon"], h["lat"]])[1]]
        self.gateway = next(n for n, h in self.hubs.items() if h["gateway"])
        # villages + hospitals in pilot area
        f = PROC / "pilot_places.gpkg"
        pl = gpd.read_file(f if f.exists() else PROC / "osm" / "places.gpkg")
        pl = pl.cx[87.95:89.0, 26.85:28.2]
        pl = pl[pl.place.isin(list(POP_DEFAULT)) & pl.name.notna()].reset_index(drop=True)
        pl["pop_estimated"] = pl.population.isna()
        pl["pop"] = pl.population.fillna(pl.place.map(POP_DEFAULT))
        d, idx = self.ntree.query(np.c_[pl.geometry.x, pl.geometry.y])
        pl["node"] = [self.nodes[i] for i in idx]; pl["snap_km"] = d * 111
        self.villages = pl
        f = PROC / "pilot_hospitals.gpkg"
        hp = gpd.read_file(f if f.exists() else PROC / "osm" / "hospitals.gpkg").cx[87.95:89.0, 26.65:28.2].reset_index(drop=True)
        d, idx = self.ntree.query(np.c_[hp.geometry.x, hp.geometry.y])
        hp["node"] = [self.nodes[i] for i in idx]
        self.hospitals = hp[d * 111 < 3].reset_index(drop=True)
        self.base_hub = self._hub_paths(self.G)
        self.base_gw = nx.single_source_dijkstra_path_length(self.G, self.hubs[self.gateway]["node"], weight="length")
        self.base_hosp = nx.multi_source_dijkstra_path_length(self.G, set(self.hospitals.node), weight="length")
        self.update()

    def _hub_paths(self, G):
        out = {}
        gw = self.hubs[self.gateway]["node"]
        try:
            lengths, paths = nx.single_source_dijkstra(G, gw, weight="length")
        except nx.NodeNotFound:
            lengths, paths = {}, {}
        for n, h in self.hubs.items():
            out[n] = (lengths.get(h["node"]), paths.get(h["node"]))
        return out

    def load_overrides(self):
        """Active officer road reports. They describe the road *now*, so a historical replay ignores them
        (same rule as real sensor readings, D39)."""
        if self.eng.scenario.get("mode") == "replay":
            return {}
        now = datetime.now().isoformat(timespec="seconds")
        rows = db.q("SELECT * FROM road_overrides WHERE expires_at > ? ORDER BY created_at", (now,))
        return {int(r["eid"]): r for r in rows if 0 <= int(r["eid"]) < len(self.edges)}

    def update(self):
        lev = self.eng.results["S"]["level"]
        self.edge_level = np.array([max((lev[c] for c in cells), default=0) for cells in self.edge_cells])
        self.overrides = self.load_overrides()
        uv = lambda e: (self.edges.u.iat[e], self.edges.v.iat[e])
        cleared = {uv(e) for e, o in self.overrides.items() if o["status"] == "clear"}
        cleared |= {(b, a) for a, b in cleared}
        reported = {uv(e) for e, o in self.overrides.items() if o["status"] == "blocked"}
        model = {(r.u, r.v) for r, l in zip(self.edges.itertuples(), self.edge_level) if l >= BLOCK_LEVEL}
        # final rule: reported blocked, or model-blocked and not reported clear
        self.edge_blocked = np.array([((r.u, r.v) in reported) or (l >= BLOCK_LEVEL and (r.u, r.v) not in cleared)
                                      for r, l in zip(self.edges.itertuples(), self.edge_level)])
        blocked = reported | (model - cleared)
        H = self.G.copy()
        H.remove_edges_from([(u, v) for u, v in blocked if H.has_edge(u, v)])
        # moderate-risk edges get a 50 % travel penalty, unless an officer has reported the segment open
        for u, v, d in H.edges(data=True):
            d["w"] = d["length"] * (1.5 if self.edge_level[d["eid"]] == 1 and (u, v) not in cleared else 1.0)
        self.H = H
        gw = self.hubs[self.gateway]["node"]
        lengths, paths = nx.single_source_dijkstra(H, gw, weight="w")
        self.conn = {}
        for n, h in self.hubs.items():
            if h["gateway"]:
                continue
            L0, P0 = self.base_hub[n]
            L1, P1 = lengths.get(h["node"]), paths.get(h["node"])
            if L0 is None:
                status = "not on network"
            elif L1 is None:
                status = "CUT OFF"
            elif L1 > 1.1 * L0:
                status = "DETOUR"
            else:
                status = "CONNECTED"
            self.conn[n] = {"hub": n, "status": status, "base_km": None if L0 is None else round(L0 / 1000, 1),
                            "current_km": None if L1 is None else round(L1 / 1000, 1),
                            "base_path": P0, "current_path": P1,
                            "blocked_on_base_route": int(sum(1 for a, b in zip(P0 or [], (P0 or [])[1:])
                                                             if not H.has_edge(a, b)))}
        self.hosp_now = nx.multi_source_dijkstra_path_length(H, set(self.hospitals.node), weight="length") \
            if len(self.hospitals) else {}
        self.gw_reach = set(lengths); self.now_gw = lengths
        self._prioritise()

    def _prioritise(self):
        S = self.eng.grids["S"]; sc = self.eng.results["S"]["score"]; lv = self.eng.results["S"]["level"]
        cell_idx = cKDTree(np.c_[S.lon, S.lat]).query(np.c_[self.villages.geometry.x, self.villages.geometry.y])[1]
        v = self.villages.copy()
        v["risk_score"] = sc[cell_idx]; v["risk_level"] = lv[cell_idx]; v["district"] = S.district.values[cell_idx]
        base = v.node.map(self.base_hosp); now = v.node.map(self.hosp_now)
        v["hosp_km_base"] = base / 1000; v["hosp_km_now"] = now / 1000
        v["cut_off"] = ~v.node.isin(self.gw_reach)
        gb = v.node.map(self.base_gw); gn = v.node.map(self.now_gw)
        ratio = (gn / gb).replace([np.inf], np.nan)
        v["access_loss"] = np.where(v.cut_off, 1.0, np.clip(ratio.fillna(1) - 1, 0, 1))
        v["detour_pct"] = np.where(v.cut_off, np.nan, (ratio - 1) * 100)
        hosp = np.clip(v.hosp_km_now.fillna(60) / 30, 0, 1)
        popf = np.log10(v["pop"] + 1) / 5
        v["isolation"] = v.access_loss; v["hospital_factor"] = hosp; v["pop_factor"] = popf
        v["need"] = np.maximum(v.risk_score, v.access_loss)
        v["priority"] = v.need * popf * (0.5 + 0.5 * hosp)
        self.prio = v.sort_values("priority", ascending=False)

    # ------------------------------------------------------------ API views
    def write_static_geojson(self, path):
        """Static road geometry (feature id = edge index); risk levels are sent separately via /api/roads."""
        feats = [{"type": "Feature", "id": int(r.Index),
                  "properties": {},
                  "geometry": {"type": "LineString", "coordinates": [[round(x, 4), round(y, 4)] for x, y in r.geometry.simplify(0.0002).coords]}}
                 for r in self.edges.itertuples()]
        path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))

    def roads_levels(self):
        return {"level": self.edge_level.tolist(), "block_level": BLOCK_LEVEL, "overrides": self.overrides_view()}

    def edge_info(self, eid):
        r = self.edges.iloc[eid]
        mid = r.geometry.interpolate(0.5, normalized=True)
        return {"eid": int(eid), "name": _s(r["name"]), "ref": _s(r["ref"]), "highway": _s(r["highway"]),
                "length_m": round(float(r.length_m)), "lon": round(mid.x, 5), "lat": round(mid.y, 5),
                "model_level": int(self.edge_level[eid]), "model_blocked": bool(self.edge_level[eid] >= BLOCK_LEVEL),
                "geometry": {"type": "LineString", "coordinates": [[round(x, 5), round(y, 5)] for x, y in r.geometry.coords]}}

    def overrides_view(self):
        return [self.edge_info(e) | {k: o[k] for k in ("status", "reason", "created_by", "created_at", "expires_at")}
                | {"simulated": bool(o["simulated"])} for e, o in self.overrides.items()]

    def nearest_edge(self, lon, lat):
        """Pilot road segment nearest to a map pick (for officer road reports); None if > NEAREST_MAX_M away."""
        idx, dist = self.edges.sindex.nearest(Point(lon, lat), return_all=False, return_distance=True)
        eid = int(idx[1][0])
        d_m = float(dist[0]) * 111_000 * max(np.cos(np.radians(lat)), 0.5)   # degrees -> metres (approximate)
        if d_m > NEAREST_MAX_M:
            return None
        o = self.overrides.get(eid)
        return self.edge_info(eid) | {"distance_m": round(d_m), "override": None if o is None else o["status"]}

    def roads_geojson(self, min_level=0):
        feats = []
        for r, l, b in zip(self.edges.itertuples(), self.edge_level, self.edge_blocked):
            o = self.overrides.get(r.Index)
            if l < min_level and not b and o is None:
                continue
            feats.append({"type": "Feature", "properties": {"eid": r.Index, "level": int(l), "blocked": bool(b),
                                                            "name": _s(r.name), "ref": _s(r.ref), "highway": _s(r.highway),
                                                            "officer_report": None if o is None else o["status"],
                                                            "officer_report_reason": None if o is None else o["reason"],
                                                            "officer_report_simulated": None if o is None else bool(o["simulated"])},
                          "geometry": {"type": "LineString", "coordinates": [[round(x, 5), round(y, 5)] for x, y in r.geometry.coords]}})
        return {"type": "FeatureCollection", "features": feats}

    def _path_geom(self, path):
        if not path:
            return None
        return {"type": "LineString", "coordinates": [[float(c) for c in n.split(",")] for n in path]}

    def connectivity(self):
        out = []
        for n, c in self.conn.items():
            out.append({k: v for k, v in c.items() if not k.endswith("_path")} |
                       {"lon": self.hubs[n]["lon"], "lat": self.hubs[n]["lat"],
                        "base_route": self._path_geom(c["base_path"]),
                        "current_route": self._path_geom(c["current_path"]) if c["status"] in ("DETOUR",) else None})
        n_blocked = int(self.edge_blocked.sum())
        km_blocked = float(self.edges.length_m.values[self.edge_blocked].sum() / 1000)
        st = [o["status"] for o in self.overrides.values()]
        return {"gateway": self.gateway, "hubs": out, "edges_blocked": n_blocked, "km_blocked": round(km_blocked, 1),
                "edges_total": len(self.edges), "reported_blocked": st.count("blocked"), "reported_clear": st.count("clear"),
                "reports_simulated": any(o["simulated"] for o in self.overrides.values()),
                "rule": f"edge blocked if any cell it crosses is {LEVELS[BLOCK_LEVEL]} or above, unless an officer reported it "
                        "open; an officer report of debris blocks it regardless of the model"}

    def priority_table(self, limit=50):
        cols = ["name", "place", "district", "pop", "pop_estimated", "risk_score", "risk_level", "cut_off", "access_loss", "detour_pct",
                "hosp_km_base", "hosp_km_now", "isolation", "hospital_factor", "priority"]
        t = self.prio.head(limit)
        rows = []
        for r, g in zip(t[cols].to_dict("records"), t.geometry):
            r = {k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()}
            for k in ("risk_score", "hosp_km_base", "hosp_km_now", "isolation", "hospital_factor", "priority", "access_loss", "detour_pct"):
                if r[k] is not None:
                    r[k] = round(float(r[k]), 3)
            r["risk_level_name"] = LEVELS[int(r["risk_level"])]
            r.update(lon=g.x, lat=g.y, pop=int(r["pop"]), cut_off=bool(r["cut_off"]), pop_estimated=bool(r["pop_estimated"]),
                     risk_level=int(r["risk_level"]))
            rows.append(r)
        return {"rows": rows, "formula": "priority = need x pop_factor x (0.5 + 0.5 x hospital_factor); need = max(landslide risk score, access loss); "
                "access loss = 1 if cut off from the Siliguri gateway, else min(1, extra route length fraction); "
                "pop_factor = log10(pop+1)/5; hospital_factor = min(1, road km to nearest reachable hospital / 30)",
                "population_note": "OSM population tag where present, else default by place type (estimated)"}

    def route(self, src, dst):
        a = self.hubs[src]["node"] if src in self.hubs else src
        b = self.hubs[dst]["node"] if dst in self.hubs else dst
        res = {}
        for k, G, w in (("normal", self.G, "length"), ("current", self.H, "w")):
            try:
                p = nx.shortest_path(G, a, b, weight=w)
                res[k] = {"km": round(sum(self.G[u][v]["length"] for u, v in zip(p, p[1:])) / 1000, 1), "geometry": self._path_geom(p)}
            except (nx.NetworkXNoPath, nx.NodeNotFound):
                res[k] = None
        return res
