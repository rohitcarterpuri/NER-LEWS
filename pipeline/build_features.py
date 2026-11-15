"""Build per-cell features for the NER 0.05 deg grid and the Sikkim 0.02 deg grid.

Every feature is a statistic inside a 0.05 x 0.05 deg window centred on the cell centre, so the
model sees the same feature scale in training (NER grid) and in the Sikkim drill-down.

Features
  terrain (Copernicus GLO-90): elev mean/std, relief (max-min), slope mean, frac slope>30, frac slope>45,
      northness/eastness (slope-weighted), laplacian curvature, TWI (pysheds D8 at 270 m)
  land cover (ESA WorldCover 2021, read at 1/10 res): frac tree / crop / built / bare / grass+shrub
  rainfall climatology (IMD 0.25 deg, 2005-2024): mean annual total, mean annual max 1-day, max 3-day
Labels: NASA GLC events with location_accuracy <= 10 km falling inside the cell.
"""
import time
import numpy as np, pandas as pd, geopandas as gpd, rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject
from scipy import ndimage as ndi
from shapely.geometry import box
from common import RAW, PROC, CACHE, NER_BBOX, SIKKIM_BBOX, GRID_RES, SIKKIM_RES, ner_states

T0 = time.time()
def log(*a): print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)

# ---------------------------------------------------------------- study region
states = ner_states()
allst = gpd.read_file(RAW / "boundaries" / "Admin2.shp").to_crs(4326)
wb = allst[allst.ST_NM == "West Bengal"].geometry.union_all()
darj = wb.intersection(box(87.9, 26.85, 89.0, 27.3))          # Darjeeling + Kalimpong hills (NH10 corridor)
region = gpd.GeoDataFrame({"state": list(states.state) + ["West Bengal (Darjeeling hills)"]},
                          geometry=list(states.geometry) + [darj], crs=4326)
region.to_file(PROC / "study_region.gpkg")

# ---------------------------------------------------------------- DEM derivatives (90 m)
src = rasterio.open(PROC / "dem_ner_90m.tif")
dem = src.read(1).astype("float32"); dem[dem < -500] = np.nan
tr = src.transform; H, W = dem.shape; p = tr.a
lats = tr.f + (np.arange(H) + 0.5) * tr.e
dy = p * 111320.0
dx = (p * 111320.0 * np.cos(np.radians(lats))).astype("float32")[:, None]
gy, gx = np.gradient(dem)
dzdx = gx / dx; dzdy = -gy / dy; del gx, gy
slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy))).astype("float32")
asp = np.arctan2(-dzdx, -dzdy)
sw = np.sin(np.radians(slope))
north = (np.cos(asp) * sw).astype("float32"); east = (np.sin(asp) * sw).astype("float32")
del dzdx, dzdy, asp, sw
curv = (ndi.laplace(np.nan_to_num(dem, nan=0.0)) / (dy * dy)).astype("float32"); curv[np.isnan(dem)] = np.nan
log("slope/aspect/curvature done", dem.shape)

# ---------------------------------------------------------------- TWI at 270 m with pysheds
def compute_twi():
    if not hasattr(np, "in1d"):
        np.in1d = np.isin  # pysheds uses np.in1d (removed in numpy 2.x)
    from pysheds.grid import Grid
    f = 3
    h3, w3 = H // f, W // f
    d3 = np.nanmean(dem[:h3 * f, :w3 * f].reshape(h3, f, w3, f), axis=(1, 3))
    tr3 = tr * tr.scale(f, f)
    tmp = CACHE / "dem_270m.tif"
    with rasterio.open(tmp, "w", driver="GTiff", height=h3, width=w3, count=1, dtype="float32",
                       crs=src.crs, transform=tr3, nodata=-9999) as o:
        o.write(np.nan_to_num(d3, nan=-9999).astype("float32"), 1)
    g = Grid.from_raster(str(tmp)); r = g.read_raster(str(tmp))
    r = g.fill_depressions(g.fill_pits(r)); r = g.resolve_flats(r)
    fdir = g.flowdir(r); acc = np.asarray(g.accumulation(fdir), dtype="float32")
    s3 = np.nanmean(slope[:h3 * f, :w3 * f].reshape(h3, f, w3, f), axis=(1, 3))
    lat3 = tr3.f + (np.arange(h3) + 0.5) * tr3.e
    cw = (tr3.a * 111320.0 * np.cos(np.radians(lat3)))[:, None]          # cell width (m)
    twi = np.log((acc + 1) * cw / np.tan(np.radians(np.maximum(s3, 0.5))))
    twi[np.isnan(d3)] = np.nan
    return twi.astype("float32"), tr3

try:
    twi, tr_twi = compute_twi(); twi_note = "pysheds D8 @270m"
except Exception as e:  # fallback: topographic position index proxy
    log("TWI failed, fallback to TPI proxy:", e)
    tpi = dem - ndi.uniform_filter(np.nan_to_num(dem), 11)
    twi, tr_twi = (-tpi).astype("float32"), tr; twi_note = "FALLBACK -TPI proxy"
log("TWI:", twi_note)

# ---------------------------------------------------------------- land cover (WorldCover overview, remote COG)
def landcover():
    out = np.zeros((H, W), dtype="uint8")
    url = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_{t}_Map.tif"
    cache = CACHE / "worldcover"; cache.mkdir(exist_ok=True)
    with rasterio.Env(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
        for la in (21, 24, 27):
            for lo in (87, 90, 93, 96):
                t = f"N{la:02d}E{lo:03d}"; cf = cache / f"{t}.tif"
                if not cf.exists():
                    try:
                        with rasterio.open(url.format(t=t)) as s:
                            a = s.read(1, out_shape=(s.height // 10, s.width // 10), resampling=Resampling.mode)
                            m = s.meta.copy(); m.update(height=a.shape[0], width=a.shape[1], compress="deflate",
                                                        transform=s.transform * s.transform.scale(10, 10))
                        with rasterio.open(cf, "w", **m) as o: o.write(a, 1)
                    except Exception as e:
                        log("worldcover tile missing", t, e); continue
                with rasterio.open(cf) as s:
                    tmp = np.zeros((H, W), dtype="uint8")
                    reproject(s.read(1), tmp, src_transform=s.transform, src_crs=s.crs,
                              dst_transform=tr, dst_crs=src.crs, resampling=Resampling.nearest, dst_nodata=0)
                    out = np.where(tmp > 0, tmp, out)
    return out

lc = landcover(); log("landcover classes", np.unique(lc[::50, ::50]))

# ---------------------------------------------------------------- windowed statistics
def window_stats(rast, rtr, n, lon, lat, how="mean"):
    """Statistic of `rast` in an n x n pixel window centred on each (lon, lat)."""
    valid = ~np.isnan(rast) if rast.dtype.kind == "f" else np.ones(rast.shape, bool)
    if how == "mean":
        num = ndi.uniform_filter(np.where(valid, rast, 0).astype("float64"), n, mode="constant")
        den = ndi.uniform_filter(valid.astype("float64"), n, mode="constant")
        res = np.where(den > 0.2, num / np.maximum(den, 1e-9), np.nan)
    elif how == "max":
        res = ndi.maximum_filter(np.where(valid, rast, -1e9), n, mode="nearest")
    elif how == "min":
        res = ndi.minimum_filter(np.where(valid, rast, 1e9), n, mode="nearest")
    col = ((np.asarray(lon) - rtr.c) / rtr.a).astype(int)
    row = ((np.asarray(lat) - rtr.f) / rtr.e).astype(int)
    ok = (row >= 0) & (row < rast.shape[0]) & (col >= 0) & (col < rast.shape[1])
    v = np.full(len(col), np.nan); v[ok] = res[row[ok], col[ok]]
    return v


def make_grid(bbox, res, name):
    lo = np.arange(bbox[0] + res / 2, bbox[2], res); la = np.arange(bbox[1] + res / 2, bbox[3], res)
    LO, LA = np.meshgrid(lo, la)
    g = gpd.GeoDataFrame({"lon": LO.ravel().round(4), "lat": LA.ravel().round(4)},
                         geometry=gpd.points_from_xy(LO.ravel(), LA.ravel()), crs=4326)
    g = gpd.sjoin(g, region, predicate="within", how="inner").drop(columns="index_right")
    g = g.drop_duplicates(subset=["lon", "lat"]).reset_index(drop=True)
    g.insert(0, "cell_id", [f"{name}_{a:.3f}_{b:.3f}" for a, b in zip(g.lon, g.lat)])
    return g


def features(g):
    n = int(round(GRID_RES / p))                      # 60 px window at 90 m
    lon, lat = g.lon.values, g.lat.values
    g["elev_mean"] = window_stats(dem, tr, n, lon, lat)
    e2 = window_stats(dem.astype("float64") ** 2, tr, n, lon, lat)
    g["elev_std"] = np.sqrt(np.maximum(e2 - g.elev_mean ** 2, 0))
    g["relief"] = window_stats(dem, tr, n, lon, lat, "max") - window_stats(dem, tr, n, lon, lat, "min")
    g["slope_mean"] = window_stats(slope, tr, n, lon, lat)
    g["frac_slope30"] = window_stats(np.where(np.isnan(slope), np.nan, (slope > 30)).astype("float32"), tr, n, lon, lat)
    g["frac_slope45"] = window_stats(np.where(np.isnan(slope), np.nan, (slope > 45)).astype("float32"), tr, n, lon, lat)
    g["northness"] = window_stats(north, tr, n, lon, lat)
    g["eastness"] = window_stats(east, tr, n, lon, lat)
    g["curvature"] = window_stats(curv, tr, n, lon, lat)
    g["twi_mean"] = window_stats(twi, tr_twi, int(round(GRID_RES / tr_twi.a)), lon, lat)
    for k, cls in {"lc_tree": [10], "lc_crop": [40], "lc_built": [50], "lc_bare": [60, 70], "lc_grass_shrub": [20, 30]}.items():
        ind = np.isin(lc, cls).astype("float32"); ind[lc == 0] = np.nan
        g[k] = window_stats(ind, tr, n, lon, lat)
    return g

# ---------------------------------------------------------------- rainfall climatology (IMD)
def rain_clim():
    import imdlib as imd
    f = CACHE / "imd_clim.nc"
    if f.exists():
        import xarray as xr; return xr.open_dataset(f)
    ds = imd.open_data("rain", 2005, 2024, "yearwise", str(RAW / "imd")).get_xarray()
    r = ds["rain"].sel(lon=slice(87.5, 98), lat=slice(21.5, 30))
    r = r.where(r >= 0)
    yr = r.groupby("time.year")
    clim = xr_merge(annual=yr.sum(min_count=300).mean("year"),
                    max1d=yr.max().mean("year"),
                    max3d=r.rolling(time=3).sum().groupby("time.year").max().mean("year"))
    clim.to_netcdf(f); return clim

def xr_merge(**kw):
    import xarray as xr
    return xr.Dataset({k: v for k, v in kw.items()})

def add_rain(g, clim):
    import xarray as xr
    pts = dict(lon=xr.DataArray(g.lon.values, dims="c"), lat=xr.DataArray(g.lat.values, dims="c"))
    for k, col in (("annual", "rain_annual_mm"), ("max1d", "rain_max1d_mm"), ("max3d", "rain_max3d_mm")):
        v = clim[k].interp(**pts).values
        vn = clim[k].sel(**pts, method="nearest").values
        v = np.where(np.isnan(v), vn, v)
        g[col] = v
    # fill remaining gaps (cells beyond IMD land mask) with nearest valid IMD cell
    for col in ("rain_annual_mm", "rain_max1d_mm", "rain_max3d_mm"):
        if g[col].isna().any():
            ok = g[col].notna()
            from scipy.spatial import cKDTree
            t = cKDTree(g.loc[ok, ["lon", "lat"]].values)
            _, i = t.query(g.loc[~ok, ["lon", "lat"]].values)
            g.loc[~ok, col] = g.loc[ok, col].values[i]
    return g

# ---------------------------------------------------------------- labels (NASA GLC)
def glc_events():
    d = pd.read_csv(RAW / "glc" / "glc.csv")
    d = d[d.longitude.between(NER_BBOX[0], NER_BBOX[2]) & d.latitude.between(NER_BBOX[1], NER_BBOX[3])]
    d["date"] = pd.to_datetime(d.event_date, format="%m/%d/%Y %I:%M:%S %p", errors="coerce")
    e = gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.longitude, d.latitude), crs=4326)
    e = gpd.sjoin(e, region, predicate="within", how="inner").drop(columns="index_right")
    keep = ["event_id", "date", "event_title", "location_description", "location_accuracy", "landslide_category",
            "landslide_trigger", "landslide_size", "fatality_count", "source_name", "source_link", "state",
            "longitude", "latitude", "geometry"]
    return e[keep].reset_index(drop=True)


def label(g, ev, res):
    good = ev[ev.location_accuracy.isin(["exact", "1km", "5km", "10km"])]
    ci = np.floor((good.longitude - NER_BBOX[0]) / res).astype(int)
    ri = np.floor((good.latitude - NER_BBOX[1]) / res).astype(int)
    key = pd.Series(1, index=pd.MultiIndex.from_arrays([ci, ri])).groupby(level=[0, 1]).sum()
    gc = np.floor((g.lon - NER_BBOX[0]) / res).astype(int); gr = np.floor((g.lat - NER_BBOX[1]) / res).astype(int)
    g["n_events"] = [int(key.get((a, b), 0)) for a, b in zip(gc, gr)]
    g["label"] = (g.n_events > 0).astype(int)
    return g


if __name__ == "__main__":
    ev = glc_events(); ev.to_file(PROC / "glc_events_ner.gpkg"); log("GLC events in study region:", len(ev))
    clim = rain_clim(); log("IMD climatology done")
    ner = make_grid(NER_BBOX, GRID_RES, "N"); log("NER cells", len(ner))
    ner = add_rain(features(ner), clim); ner = label(ner, ev, GRID_RES)
    ner.drop(columns="geometry").to_parquet(PROC / "grid_ner.parquet"); log("NER features saved; positives:", ner.label.sum())
    sk = make_grid(SIKKIM_BBOX, SIKKIM_RES, "S")
    sk = sk[sk.state.isin(["Sikkim", "West Bengal (Darjeeling hills)"])].reset_index(drop=True)
    sk = add_rain(features(sk), clim)
    sk.drop(columns="geometry").to_parquet(PROC / "grid_sikkim.parquet"); log("Sikkim cells", len(sk))
    (PROC / "feature_notes.txt").write_text(f"TWI: {twi_note}\n")
    print(ner.describe().T.round(3).to_string())
