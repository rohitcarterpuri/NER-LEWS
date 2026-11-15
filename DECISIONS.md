# Decisions, shortcuts, fallbacks and mocks

Each entry: what, why, impact on claims. Use this list for the "Limitations" section of the report.

| # | Decision | Why | Impact / limitation |
|---|----------|-----|---------------------|
| D1 | Native Windows + SQLite instead of WSL2 + Docker + PostGIS | WSL2 and Docker Desktop are not installed; installing needs admin + reboot. Data volume is small (~10k grid cells) | Spatial ops done in Python (geopandas/shapely), not SQL. No multi-user DB concurrency. A docker-compose file is optional future work |
| D2 | NASA Global Landslide Catalog = legacy data.nasa.gov export (2007-2016) | The original Socrata URL is 404; the legacy CSV URL is open. Newer COOLR data needs the Landslide Viewer UI | Inventory ends Oct 2016; location accuracy is 1-50 km; strong reporting bias toward roads/towns |
| D3 | OSM from Geofabrik `north-eastern-zone` PBF instead of Overpass/osmnx | Overpass endpoints timed out from this network | Snapshot as of download date (2026-11-15) |
| D4 | Historical rainfall from IMD 0.25 deg gridded daily (imdlib) instead of Open-Meteo archive | Official Indian product, no key, no rate limits; Open-Meteo forecast endpoint returned "daily limit exceeded" from this IP | 0.25 deg (~27 km) resolution smooths local convective rain |
| D5 | Soil moisture from Open-Meteo archive (ERA5/ERA5-Land daily mean), cached to disk | Only free no-key gridded soil-moisture source verified | Reanalysis, not observed; coarse |
| D6 | Copernicus DEM GLO-90 (90 m) instead of GLO-30 | 50 tiles x 5 MB vs ~2 GB; model operates at 0.05 deg cells so 90 m is sufficient | Slope slightly underestimated vs 30 m |
| D7 | Model unit = 0.05 deg cell (~5.5 km) over NER; Sikkim drill-down at 0.02 deg using the SAME 0.05 deg feature window | Consistent feature scale between training and prediction; GLC positional error (1-50 km) makes finer labels meaningless | Not a slope-unit/hillslope-scale model; it is a regional screening model |
| D8 | No GNU make on Windows: `make.bat` wrapper + a Makefile for Linux | Avoid extra installs | `.\make demo` in PowerShell |
