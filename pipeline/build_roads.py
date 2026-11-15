"""Sikkim pilot road network: noded OSM roads -> edges.gpkg (u, v, length_m, name, ref, highway) + hubs.json.

Includes trunk..tertiary + unclassified roads within the pilot bbox (Sikkim, Darjeeling/Kalimpong hills, Siliguri).
"""
import json
import numpy as np, pyogrio, geopandas as gpd, pandas as pd
from shapely.geometry import LineString, Point
from shapely.ops import unary_union
from shapely.strtree import STRtree
from common import RAW, PROC

BBOX = (87.95, 26.65, 89.0, 28.2)
PBF = str(RAW / "osm" / "ne-india.osm.pbf")
CLASSES = ("motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link",
           "primary_link", "secondary_link", "tertiary_link", "unclassified")

# District HQs + gateway. Coordinates looked up from OSM places when available, else these approximations.
HUBS = {"Siliguri": (88.3953, 26.7271), "Gangtok": (88.6138, 27.3314), "Namchi": (88.3640, 27.1660),
        "Gyalshing": (88.2580, 27.2890), "Mangan": (88.5330, 27.5070), "Pakyong": (88.5937, 27.2397),
        "Soreng": (88.2028, 27.1673), "Kalimpong": (88.4695, 27.0594), "Darjeeling": (88.2627, 27.0410)}


def hav_m(coords):
    c = np.radians(np.asarray(coords))
    d = c[1:] - c[:-1]
    a = np.sin(d[:, 1] / 2) ** 2 + np.cos(c[:-1, 1]) * np.cos(c[1:, 1]) * np.sin(d[:, 0] / 2) ** 2
    return float((6371000 * 2 * np.arcsin(np.sqrt(a))).sum())


if __name__ == "__main__":
    where = "highway IN (" + ",".join(f"'{c}'" for c in CLASSES) + ")"
    r = pyogrio.read_dataframe(PBF, layer="lines", where=where, bbox=BBOX)
    r["ref"] = r.other_tags.str.extract(r'"ref"=>"([^"]*)"')[0]
    r = r[["osm_id", "name", "highway", "ref", "geometry"]].reset_index(drop=True)
    print("raw ways", len(r))
    noded = unary_union(list(r.geometry))
    segs = list(noded.geoms) if hasattr(noded, "geoms") else [noded]
    tree = STRtree(list(r.geometry))
    rows = []
    for s in segs:
        mid = s.interpolate(0.5, normalized=True)
        j = tree.nearest(mid)
        a, b = s.coords[0], s.coords[-1]
        rows.append({"u": f"{a[0]:.6f},{a[1]:.6f}", "v": f"{b[0]:.6f},{b[1]:.6f}", "length_m": hav_m(s.coords),
                     "name": r.name[j], "ref": r.ref[j], "highway": r.highway[j], "geometry": s})
    e = gpd.GeoDataFrame(rows, crs=4326)
    e = e[e.length_m > 1].reset_index(drop=True)
    e.to_file(PROC / "roads_sikkim_edges.gpkg")
    print("edges", len(e), "total km", round(e.length_m.sum() / 1000))

    places = gpd.read_file(PROC / "osm" / "places.gpkg")
    hubs = {}
    for n, (lo, la) in HUBS.items():
        m = places[(places.name.str.lower() == n.lower()) & places.place.isin(["city", "town", "village"])]
        if len(m):
            g = m.geometry.iloc[0]
            if abs(g.x - lo) < 0.1 and abs(g.y - la) < 0.1:
                lo, la = g.x, g.y
        hubs[n] = {"lon": lo, "lat": la, "gateway": n == "Siliguri"}
    (PROC / "hubs.json").write_text(json.dumps(hubs, indent=1))
    print("hubs", hubs)
