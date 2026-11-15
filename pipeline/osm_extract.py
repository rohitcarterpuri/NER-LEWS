"""Extract roads, settlements, hospitals, districts and rivers from the Geofabrik NE-India PBF (offline)."""
import re, pyogrio, geopandas as gpd, pandas as pd
from common import RAW, PROC

PBF = str(RAW / "osm" / "ne-india.osm.pbf")
OUT = PROC / "osm"; OUT.mkdir(exist_ok=True)
CFG = {"OSM_USE_CUSTOM_INDEXING": "NO"}


def tag(other, key):
    if not isinstance(other, str):
        return None
    m = re.search(rf'"{key}"=>"([^"]*)"', other)
    return m.group(1) if m else None


def read(layer, where):
    return pyogrio.read_dataframe(PBF, layer=layer, where=where)

# Roads (major network, whole NER)
roads = read("lines", "highway IN ('motorway','trunk','primary','secondary','tertiary',"
                      "'motorway_link','trunk_link','primary_link','secondary_link')")
roads = roads[["osm_id", "name", "highway", "other_tags", "geometry"]]
roads["ref"] = roads.other_tags.map(lambda t: tag(t, "ref"))
roads = roads.drop(columns="other_tags")
roads.to_file(OUT / "roads_major.gpkg"); print("roads", len(roads))

# Settlements
pts = read("points", "place IN ('city','town','village','hamlet','suburb')")
pts["population"] = pd.to_numeric(pts.other_tags.map(lambda t: tag(t, "population")), errors="coerce")
pts = pts[["osm_id", "name", "place", "population", "geometry"]]
pts.to_file(OUT / "places.gpkg"); print("places", len(pts), "with pop tag", pts.population.notna().sum())

# Hospitals / health centres (points + polygons -> points)
hp = read("points", "other_tags LIKE '%\"amenity\"=>\"hospital\"%' OR other_tags LIKE '%\"amenity\"=>\"clinic\"%' "
                    "OR other_tags LIKE '%\"healthcare\"=>\"hospital\"%'")
hp["amenity"] = hp.other_tags.map(lambda t: tag(t, "amenity") or tag(t, "healthcare"))
hy = read("multipolygons", "amenity IN ('hospital','clinic')")
hy["geometry"] = hy.geometry.representative_point()
h = pd.concat([hp[["osm_id", "name", "amenity", "geometry"]],
               hy.assign(osm_id=hy.osm_id.fillna(hy.osm_way_id))[["osm_id", "name", "amenity", "geometry"]]], ignore_index=True)
gpd.GeoDataFrame(h, crs=4326).to_file(OUT / "hospitals.gpkg"); print("hospitals", len(h))

# Districts (admin_level 5 in India)
d = read("multipolygons", "boundary='administrative' AND admin_level='5'")
d = d[["osm_id", "name", "geometry"]]
d.to_file(OUT / "districts.gpkg"); print("districts", len(d))

# Rivers
r = read("lines", "waterway='river'")[["osm_id", "name", "geometry"]]
r.to_file(OUT / "rivers.gpkg"); print("rivers", len(r))
