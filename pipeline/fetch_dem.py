"""Download Copernicus DEM GLO-90 tiles (AWS open data, anonymous) covering the NER and mosaic them."""
import requests, rasterio
from rasterio.merge import merge
from shapely.geometry import box
from common import RAW, PROC, ner_states, NER_BBOX

URL = "https://copernicus-dem-90m.s3.amazonaws.com/{n}/{n}.tif"
out_dir = RAW / "dem"; out_dir.mkdir(exist_ok=True)
union = ner_states().union_all().buffer(0.1)
files = []
for lat in range(21, 30):
    for lon in range(88, 98):
        if not union.intersects(box(lon, lat, lon + 1, lat + 1)):
            continue
        n = f"Copernicus_DSM_COG_30_N{lat:02d}_00_E{lon:03d}_00_DEM"
        f = out_dir / f"{n}.tif"
        if not f.exists():
            r = requests.get(URL.format(n=n), timeout=120)
            if r.status_code != 200:
                print("missing", n, r.status_code); continue
            f.write_bytes(r.content)
        files.append(f)
print("tiles:", len(files))
srcs = [rasterio.open(f) for f in files]
mosaic, tr = merge(srcs, bounds=NER_BBOX, nodata=-9999)
meta = srcs[0].meta.copy()
meta.update(height=mosaic.shape[1], width=mosaic.shape[2], transform=tr, nodata=-9999,
            compress="deflate", tiled=True, driver="GTiff", count=1, dtype="float32")
with rasterio.open(PROC / "dem_ner_90m.tif", "w", **meta) as dst:
    dst.write(mosaic.astype("float32"))
print("mosaic", mosaic.shape)
