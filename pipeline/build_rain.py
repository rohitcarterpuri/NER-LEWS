"""Compact IMD 0.25 deg daily rainfall cube for the NER (2005-2025) + per-pixel percentile tables.

Outputs (data/processed):
  imd_ner.npz   dates, lat, lon, rain[t, y, x] (mm/day, NaN outside IMD land mask)
  rain_pct.npz  q (quantile levels), tables[w] -> [len(q), y, x] rainfall amount at each quantile
                for antecedent windows w = 1, 3, 7, 14 days, computed over 2005-2024 (all days of year)
"""
import numpy as np, imdlib as imd
from common import RAW, PROC

WINDOWS = (1, 3, 7, 14)
Q = np.array([0.0, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.925, 0.95, 0.97, 0.98, 0.99, 0.995, 0.998, 0.999, 1.0])


def antecedent(rain, w):
    """Sum of the last w days (inclusive) along axis 0; first w-1 days use partial sums."""
    c = np.cumsum(np.nan_to_num(rain), axis=0)
    out = c.copy(); out[w:] = c[w:] - c[:-w]
    return out


if __name__ == "__main__":
    ds = imd.open_data("rain", 2005, 2025, "yearwise", str(RAW / "imd")).get_xarray()
    r = ds["rain"].sel(lon=slice(87.75, 97.75), lat=slice(21.5, 29.75))
    rain = r.values.astype("float32"); rain[rain < 0] = np.nan
    dates = r.time.values.astype("datetime64[D]")
    np.savez_compressed(PROC / "imd_ner.npz", dates=dates, lat=r.lat.values, lon=r.lon.values, rain=rain)
    train = dates < np.datetime64("2025-01-01")
    tables = {}
    for w in WINDOWS:
        a = antecedent(rain, w)[train]
        a[:, np.isnan(rain[0])] = np.nan
        tables[f"w{w}"] = np.nanquantile(a, Q, axis=0).astype("float32")
    np.savez_compressed(PROC / "rain_pct.npz", q=Q, **tables)
    land = ~np.isnan(rain[0])
    print("cube", rain.shape, "land pixels", land.sum(), "dates", dates[0], dates[-1])
    for w in WINDOWS:
        t = tables[f"w{w}"]
        print(f"w{w}: median-pixel 95th pct = {np.nanmedian(t[list(Q).index(0.95)]):.1f} mm, 99th = {np.nanmedian(t[list(Q).index(0.99)]):.1f} mm")
