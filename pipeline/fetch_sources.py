"""Download all raw open-data sources (no accounts / keys). Idempotent: skips files that already exist.

  NASA Global Landslide Catalog (legacy export)  -> data/raw/glc/glc.csv
  India state boundaries (datameet)              -> data/raw/boundaries/Admin2.*
  OSM Geofabrik extracts (NE zone + eastern zone)-> data/raw/osm/*.osm.pbf
  IMD 0.25 deg daily rainfall 2005-2025 (imdlib) -> data/raw/imd/rain/*.grd
(Copernicus DEM tiles: fetch_dem.py; WorldCover: read remotely + cached by build_features.py)
"""
import requests
from common import RAW

FILES = {
    RAW / "glc" / "glc.csv": "https://data.nasa.gov/docs/legacy/Global_Landslide_Catalog_Export/Global_Landslide_Catalog_Export_rows.csv",
    RAW / "osm" / "ne-india.osm.pbf": "https://download.geofabrik.de/asia/india/north-eastern-zone-latest.osm.pbf",
    RAW / "osm" / "eastern-zone.osm.pbf": "https://download.geofabrik.de/asia/india/eastern-zone-latest.osm.pbf",
}
for ext in ("shp", "shx", "dbf", "prj"):
    FILES[RAW / "boundaries" / f"Admin2.{ext}"] = f"https://raw.githubusercontent.com/datameet/maps/master/States/Admin2.{ext}"


def download(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        print("have", dest.name); return
    print("get ", url)
    with requests.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        tmp.replace(dest)


if __name__ == "__main__":
    for dest, url in FILES.items():
        download(url, dest)
    import imdlib as imd
    d = RAW / "imd"; d.mkdir(exist_ok=True)
    for y in range(2005, 2026):
        if not (d / "rain" / f"{y}.grd").exists():
            imd.get_data("rain", y, y, fn_format="yearwise", file_dir=str(d)); print("imd", y)
    print("all sources present")
