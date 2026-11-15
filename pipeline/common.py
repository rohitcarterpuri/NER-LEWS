"""Shared paths and constants for the data pipeline."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
CACHE = DATA / "cache"
PROC = DATA / "processed"
for p in (RAW, CACHE, PROC):
    p.mkdir(parents=True, exist_ok=True)

NER_STATES = ["Arunachal Pradesh", "Assam", "Manipur", "Meghalaya",
              "Mizoram", "Nagaland", "Sikkim", "Tripura"]
# lon_min, lat_min, lon_max, lat_max
NER_BBOX = (88.0, 21.9, 97.5, 29.5)
SIKKIM_BBOX = (88.0, 27.05, 88.95, 28.15)
GRID_RES = 0.05          # NER model grid (degrees, ~5.5 km)
SIKKIM_RES = 0.02        # Sikkim drill-down grid (~2.2 km), same 0.05 deg feature window


def ner_states():
    import geopandas as gpd
    s = gpd.read_file(RAW / "boundaries" / "Admin2.shp")
    s = s[s.ST_NM.isin(NER_STATES)].to_crs(4326)
    return s.rename(columns={"ST_NM": "state"})[["state", "geometry"]].reset_index(drop=True)
