"""Build the identity's contour artwork from the real terrain (DESIGN.md: no invented visuals).

Traces elevation contours of the Sikkim pilot area (Sikkim + Darjeeling/Kalimpong hills) from the Copernicus DEM GLO-90
mosaic in data/processed and writes one SVG of plain paths (stroke = currentColor, so CSS sets the colour per theme):
  frontend/public/landing/contours-sikkim.svg   used by the project page hero and the live-map app's quiet surfaces

Every 400 m a line; every 2000 m an index line (class "i"). The DEM is block-averaged to ~0.0067 deg (~700 m) first: the
artwork is a backdrop, so the lines stay calm and the file small.

usage: .venv/Scripts/python scripts/contours.py
"""
from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import from_bounds
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from shapely.geometry import LineString

ROOT = Path(__file__).resolve().parents[1]
DEM = ROOT / "data" / "processed" / "dem_ner_90m.tif"
OUT = ROOT / "frontend" / "public" / "landing" / "contours-sikkim.svg"
W, S, E, N = 88.0, 26.75, 89.0, 28.15        # pilot area: Siliguri plains edge up to the Kangchenjunga massif
BLOCK = 8                                     # 90 m * 8 ~ 700 m
SMOOTH = 2.2                                  # Gaussian sigma in blocks: calm, legible lines for a backdrop
STEP, INDEX = 400, 2000
WIDTH = 1000                                  # SVG user units across

with rasterio.open(DEM) as src:
    z = src.read(1, window=from_bounds(W, S, E, N, src.transform)).astype("float32")
    nodata = src.nodata
z[z == nodata] = np.nan
h, w = (z.shape[0] // BLOCK) * BLOCK, (z.shape[1] // BLOCK) * BLOCK
z = np.nanmean(z[:h, :w].reshape(h // BLOCK, BLOCK, w // BLOCK, BLOCK), axis=(1, 3))
z = np.where(np.isnan(z), 0, z)
from scipy.ndimage import gaussian_filter
z = gaussian_filter(z, SMOOTH)
ny, nx = z.shape

kx = np.cos(np.radians((S + N) / 2))          # equal-ish scale on screen
height = WIDTH * (N - S) / ((E - W) * kx)
xs = np.linspace(0, WIDTH, nx); ys = np.linspace(0, height, ny)   # row 0 = north (raster order) -> y 0 at the top
levels = np.arange(STEP, float(np.nanmax(z)) + STEP, STEP)
cs = plt.contour(xs, ys, z, levels=levels)

paths = []
for lev, segs in zip(cs.levels, cs.allsegs):
    for seg in segs:
        if len(seg) < 6:
            continue
        line = LineString(seg).simplify(1.6)
        if line.length < 40:
            continue
        pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in line.coords)
        cls = ' class="i"' if lev % INDEX == 0 else ""
        paths.append(f'<polyline{cls} points="{pts}"/>')

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height:.0f}" fill="none" stroke="currentColor" '
       f'stroke-width="0.8" stroke-linejoin="round" aria-hidden="true">'
       f'<!-- Elevation contours, Sikkim + Darjeeling/Kalimpong hills ({W}-{E} E, {S}-{N} N), every {STEP} m, index every {INDEX} m. '
       f'Source: Copernicus DEM GLO-90 (scripts/contours.py) -->'
       f'<style>.i{{stroke-width:1.5}}</style>{"".join(paths)}</svg>')
OUT.write_text(svg, encoding="utf-8")
print(f"{len(paths)} lines, {len(levels)} levels to {levels[-1]:.0f} m, {OUT.stat().st_size / 1024:.0f} KB -> {OUT}")
