"""Offline basemap layers for the web map (no internet tiles needed).

data/processed/web/
  states.geojson, districts.geojson, rivers.geojson, roads_ner.geojson (trunk/primary), places.geojson
  hillshade_ner.png (+ bounds in layers.json), hillshade_sikkim.png
  grid_N.geojson, grid_S.geojson  (cell squares, feature id = row index; properties: cell_id, district)
"""
import json
import numpy as np, geopandas as gpd, pandas as pd, rasterio
from rasterio.enums import Resampling
from PIL import Image
from shapely.geometry import box
from common import PROC, GRID_RES, SIKKIM_RES

WEB = PROC / "web"; WEB.mkdir(exist_ok=True)


def save(gdf, name, tol=None, cols=None):
    g = gdf.copy()
    if tol:
        g["geometry"] = g.geometry.simplify(tol, preserve_topology=True)
    if cols:
        g = g[cols + ["geometry"]]
    g.to_file(WEB / f"{name}.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
    print(name, len(g))


def hillshade(dem, res_m, az=315, alt=45):
    gy, gx = np.gradient(dem, res_m)
    slope = np.pi / 2 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    a, z = np.radians(az), np.radians(alt)
    hs = np.sin(z) * np.sin(slope) + np.cos(z) * np.cos(slope) * np.cos(a - aspect)
    return np.clip(hs, 0, 1)


def hs_png(bounds, width, name):
    with rasterio.open(PROC / "dem_ner_90m.tif") as s:
        win = rasterio.windows.from_bounds(*bounds, transform=s.transform)
        h = int(width * (bounds[3] - bounds[1]) / (bounds[2] - bounds[0]) / np.cos(np.radians((bounds[1] + bounds[3]) / 2)))
        h = int(width * (bounds[3] - bounds[1]) / (bounds[2] - bounds[0]))
        d = s.read(1, window=win, out_shape=(h, width), resampling=Resampling.bilinear).astype("float32")
    nod = d < -500; d[nod] = 0
    res = (bounds[2] - bounds[0]) / width * 111000 * np.cos(np.radians((bounds[1] + bounds[3]) / 2))
    hs = hillshade(d * 2.0, res)  # 2x vertical exaggeration for readability
    alpha = np.where(nod, 0, (1 - hs) * 200).astype("uint8")
    img = np.dstack([np.full_like(alpha, 20), np.full_like(alpha, 30), np.full_like(alpha, 40), alpha])
    Image.fromarray(img, "RGBA").save(WEB / name, optimize=True)
    return [[bounds[0], bounds[3]], [bounds[2], bounds[3]], [bounds[2], bounds[1]], [bounds[0], bounds[1]]]


def grid_geojson(g, res, name):
    feats = []
    h = res / 2
    for i, r in enumerate(g.itertuples()):
        x, y = r.lon, r.lat
        feats.append({"type": "Feature", "id": i, "properties": {"cell_id": r.cell_id},
                      "geometry": {"type": "Polygon", "coordinates": [[[round(x - h, 4), round(y - h, 4)], [round(x + h, 4), round(y - h, 4)],
                                                                        [round(x + h, 4), round(y + h, 4)], [round(x - h, 4), round(y + h, 4)],
                                                                        [round(x - h, 4), round(y - h, 4)]]]}})
    (WEB / f"grid_{name}.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":")))
    print("grid", name, len(feats))


if __name__ == "__main__":
    region = gpd.read_file(PROC / "study_region.gpkg")
    save(region, "states", 0.005, ["state"])
    f = PROC / "districts_all.gpkg"
    d = gpd.read_file(f if f.exists() else PROC / "osm" / "districts.gpkg")
    d = d[d.intersects(region.union_all())]
    save(d, "districts", 0.003, ["name"])
    rv = gpd.read_file(PROC / "osm" / "rivers.gpkg")
    rv = rv[rv.length > 0.05]
    save(rv, "rivers", 0.003, ["name"])
    rd = gpd.read_file(PROC / "osm" / "roads_major.gpkg")
    rd = rd[rd.highway.isin(["motorway", "trunk", "primary", "secondary"])]
    save(rd, "roads_ner", 0.002, ["name", "highway", "ref"])
    pl = gpd.read_file(PROC / "osm" / "places.gpkg")
    pl = pl[pl.place.isin(["city", "town"])]
    save(pl, "places", None, ["name", "place"])
    layers = {"hillshade_ner": hs_png((88.0, 21.9, 97.5, 29.5), 2400, "hillshade_ner.png"),
              "hillshade_sikkim": hs_png((87.95, 26.8, 89.0, 28.2), 1600, "hillshade_sikkim.png")}
    (WEB / "layers.json").write_text(json.dumps(layers))
    grid_geojson(pd.read_parquet(PROC / "grid_ner.parquet"), GRID_RES, "N")
    grid_geojson(pd.read_parquet(PROC / "grid_sikkim.parquet"), SIKKIM_RES, "S")
