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
# NE-zone extract has no West Bengal; eastern-zone adds Darjeeling/Kalimpong/Siliguri (NH10 Teesta valley)
PBFS = [str(f) for f in (RAW / "osm" / "ne-india.osm.pbf", RAW / "osm" / "eastern-zone.osm.pbf") if f.exists()]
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
    parts = [pyogrio.read_dataframe(f, layer="lines", where=where, bbox=BBOX) for f in PBFS]
    r = pd.concat(parts, ignore_index=True).drop_duplicates("osm_id")
    r["ref"] = r.other_tags.str.extract(r'"ref"=>"([^"]*)"')[0]
    r = gpd.GeoDataFrame(r[["osm_id", "name", "highway", "ref", "geometry"]].reset_index(drop=True), crs=4326)
    print("PBFs:", PBFS)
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

    # pilot settlements, hospitals, districts from both extracts
    def tag(t, k):
        import re
        m = re.search(rf'"{k}"=>"([^"]*)"', t) if isinstance(t, str) else None
        return m.group(1) if m else None
    pl = pd.concat([pyogrio.read_dataframe(f, layer="points", bbox=BBOX,
                                           where="place IN ('city','town','village','hamlet','suburb')") for f in PBFS], ignore_index=True)
    pl = pl.drop_duplicates("osm_id")
    pl["population"] = pd.to_numeric(pl.other_tags.map(lambda t: tag(t, "population")), errors="coerce")
    gpd.GeoDataFrame(pl[["osm_id", "name", "place", "population", "geometry"]], crs=4326).to_file(PROC / "pilot_places.gpkg")
    hq = "other_tags LIKE '%\"amenity\"=>\"hospital\"%' OR other_tags LIKE '%\"amenity\"=>\"clinic\"%' OR other_tags LIKE '%\"healthcare\"=>\"hospital\"%'"
    hp = pd.concat([pyogrio.read_dataframe(f, layer="points", bbox=BBOX, where=hq) for f in PBFS], ignore_index=True).drop_duplicates("osm_id")
    hp["amenity"] = hp.other_tags.map(lambda t: tag(t, "amenity") or tag(t, "healthcare"))
    hy = pd.concat([pyogrio.read_dataframe(f, layer="multipolygons", bbox=BBOX, where="amenity IN ('hospital','clinic')") for f in PBFS], ignore_index=True)
    hy["osm_id"] = hy.osm_id.fillna(hy.osm_way_id); hy = hy.drop_duplicates("osm_id")
    hy["geometry"] = hy.geometry.representative_point()
    h = gpd.GeoDataFrame(pd.concat([hp[["osm_id", "name", "amenity", "geometry"]], hy[["osm_id", "name", "amenity", "geometry"]]], ignore_index=True), crs=4326)
    h.to_file(PROC / "pilot_hospitals.gpkg"); print("pilot places", len(pl), "hospitals", len(h))
    dd = pd.concat([pyogrio.read_dataframe(f, layer="multipolygons", where="boundary='administrative' AND admin_level='5'") for f in PBFS], ignore_index=True)
    dd = gpd.GeoDataFrame(dd[["osm_id", "name", "geometry"]], crs=4326).drop_duplicates("name")
    region = gpd.read_file(PROC / "study_region.gpkg").union_all()
    dd = dd[dd.intersects(region)]
    dd.to_file(PROC / "districts_all.gpkg"); print("districts_all", len(dd), sorted(dd.name)[:5], "...")
    places = gpd.read_file(PROC / "pilot_places.gpkg")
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
