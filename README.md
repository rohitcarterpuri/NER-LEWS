# NER Landslide Early Warning System (MDoNER PS 26001)

AI-based landslide risk monitoring for North-East India: susceptibility model (XGBoost) + rainfall-triggered
dynamic risk + multilingual alerts + road connectivity + village prioritisation + offline field reports.
Runs **fully offline** on one laptop after a one-time data download.

> Simulated data is always labelled **SIMULATED** in the UI and API. Limitations are in [DECISIONS.md](DECISIONS.md).

## Run the demo (no internet needed)

Open PowerShell in this folder:

```powershell
.\make demo          # starts everything -> open http://localhost:8000
```

Log in with a seeded demo account: `admin / admin123`, `officer / officer123`, `citizen / citizen123`.
Click the book icon (top right) for the guided walkthrough. Full talk track: [docs/demo-script.md](docs/demo-script.md).

Other targets: `.\make demo-lan` (phone on the same Wi-Fi; allow the Windows firewall prompt once), `.\make seed` (reset DB), `.\make test`, `.\make train`, `.\make backtest`, `.\make build`, `.\make data`.

## First-time setup (needs internet once)

| Tool | What it is | Install |
|---|---|---|
| **uv** | Fast Python package/venv manager (replaces pip + venv) | already installed |
| **Node.js 22** | JavaScript runtime used only to *build* the web app | already installed |

```powershell
.\make setup     # Python 3.11 venv (.venv) + frontend packages
.\make data      # download DEM, land cover, IMD rain, NASA GLC, OSM (~15 min, ~1 GB)
.\make train     # susceptibility model + plots -> docs/results
.\make backtest  # trigger calibration + Sikkim backtest -> docs/results
.\make build     # build the web app (frontend/dist)
.\make demo
```

## What each part is (one line each)

- **FastAPI** (`backend/app`) – Python web framework; serves the JSON API *and* the built web app on port 8000.
- **SQLite** (`data/app.db`) – single-file database for users, alerts, SMS outbox, field reports, sensor readings.
- **APScheduler** – runs a background job every minute (simulated sensor feed + risk re-evaluation + alerts).
- **XGBoost / scikit-learn / SHAP** (`ml/`) – gradient-boosted trees for susceptibility, logistic-regression baseline, SHAP explanations.
- **rasterio / geopandas / pysheds** (`pipeline/`) – read the DEM and vector data, compute slope/TWI, spatial joins.
- **NetworkX** – road graph; shortest paths for rerouting and hospital access.
- **React + Vite + TypeScript** (`frontend/`) – the web UI; Vite bundles it into static files.
- **MapLibre GL** – open-source WebGL map; all layers are local files (hillshade PNG + GeoJSON), so no tile server is needed.
- **MUI** – UI component library (tables, tabs, buttons).
- **PWA (service worker) + IndexedDB** – the app shell and data are cached for offline use; field reports are queued in the browser's IndexedDB and synced when the network returns.

## Layout

```
pipeline/   data download + feature engineering   ml/        model, risk logic, backtest
backend/    FastAPI app                           frontend/  React PWA
data/       raw (downloads), processed (features, model outputs, web layers)
docs/       results (metrics + plots), demo script, report material
tests/      pytest: risk logic, alert dedup, routing, offline-sync idempotency, API flow
```

## Live predictions

When the laptop is online, the server pulls fresh rain, soil moisture and a 3-day forecast from Open-Meteo every
3 hours (no API key) and recomputes risk + alerts. The header chip shows the data source and age
(`LIVE · updated 2 h ago`, `STALE`, `ERA5 · data to …`, `OFFLINE PROXY`). Officers can force a refresh in
Simulate → "Refresh live data now". Offline, the last good data is used and clearly labelled.
Settings: `LEWS_LIVE=0` disables refresh; `LEWS_LIVE_REFRESH_MIN` sets the interval.

## Exports and API docs

System tab → Downloads: risk grids (GeoJSON/CSV), districts, village priority, blocked roads - every file records
whether a simulation was active. The full API list is generated from code: [docs/api/endpoints.md](docs/api/endpoints.md)
(`.venv\Scripts\python scripts\export_openapi.py`). Overall documentation: [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md).

## Generic sensor ingestion

```http
POST /api/ingest/readings   (officer/admin token)
[{"sensor_id": "RG-01", "sensor_type": "rain_mm_24h", "lon": 88.61, "lat": 27.33, "value": 85, "unit": "mm", "simulated": false}]
```
`rain_mm_24h` feeds the risk model directly; other types (soil_moisture, tilt_deg, piezometer_kpa) are stored and listed.
