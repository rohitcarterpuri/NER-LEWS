# NER Landslide Early Warning System (MDoNER PS 26001)

AI-based landslide risk monitoring for North-East India: susceptibility model (XGBoost) + rainfall-triggered
dynamic risk + multilingual alerts + road connectivity + village prioritisation + offline field reports.
Runs **fully offline** on one laptop after a one-time data download.

> Simulated data is always labelled **SIMULATED** in the UI and API. Limitations are in [DECISIONS.md](DECISIONS.md).

## Run the demo (no internet needed)

Open PowerShell in this folder:

```powershell
.\make demo          # starts everything -> project page http://localhost:8000, live map http://localhost:8000/app/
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

## Deploy on Render (public link)

One Docker web service on Render's free plan serves the project page, the live map and the API ([Dockerfile](Dockerfile),
[render.yaml](render.yaml)). Every push to `main` redeploys.

1. Sign in at [render.com](https://render.com) with GitHub.
2. **New → Blueprint** → choose this repository → **Apply**. Render reads `render.yaml`, builds the image (about 5 min the
   first time) and gives a URL like `https://ner-lews.onrender.com`.
3. Optional, for NASA satellite rain: service → **Environment** → add `EARTHDATA_USERNAME` and `EARTHDATA_PASSWORD`.

What to know about the free plan (DECISIONS D48):
- It **sleeps after 15 minutes without visitors**; the next visit takes about a minute to wake it. Open the link a minute
  before a demo.
- **Nothing is kept across restarts**: the database (alerts, reports, sensors, road reports) is re-seeded and the weather
  data is fetched again (3-4 min, the header shows the fallback source until then).
- The seeded demo accounts (`admin / admin123`, ...) are public on the internet: anyone with the link can sign in, run a
  labelled simulation or reset the demo. No real SMS is sent.
- Open-Meteo's free limit is per IP address and Render's outgoing addresses are shared; when it is hit, the app falls back
  to its labelled offline data.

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

## Real-time predictions

Risk is recomputed the moment any input changes and pushed to every open browser over Server-Sent Events
(`risk` + `alert` events on `/api/alerts/stream`): no reload, no polling. Four inputs, fastest first:

| Input | Latency | Interval | Notes |
|---|---|---|---|
| **Field sensors** (rain gauges, soil-moisture probes) | ~0.8 s reading → browser (measured) | push | `POST /api/ingest/readings` with a per-device key |
| **Hourly nowcast** (Open-Meteo hourly rain, 0.5° subsample, ~141 points) | model analysis, hourly | `LEWS_NOWCAST_MIN` = 60 | updates *today's* rain everywhere |
| **Satellite** (NASA GPM IMERG Early, observed) | ~4-5 h behind real time | `LEWS_IMERG_MIN` = 30 | last-24 h total is a *floor* for today's rain; needs Earthdata login |
| **Weather model, full** (Open-Meteo, all 565 pixels) | model analysis + 3-day forecast | `LEWS_LIVE_REFRESH_MIN` = 360 | 14-day history, soil moisture, forecast |

The **Live** tab shows the freshness of each input, the sensors, and lets officers refresh a feed now. The header
chip names the freshest real source (`LIVE · hourly nowcast 12 min ago · 3 sensors`). Offline or rate-limited,
the last good data is used and labelled; a restart does not re-fetch data younger than the feed interval.
Open-Meteo's free tier allows 10 000 calls/day: a shared budget (`LEWS_OM_DAILY_BUDGET`, default 9000 estimated
units) skips a refresh rather than exceed it. `LEWS_LIVE=0` turns all feeds off.

**Satellite rain (optional):** create a free NASA Earthdata account, approve the "NASA GESDISC DATA ARCHIVE"
application in your profile, then set `EARTHDATA_USERNAME` / `EARTHDATA_PASSWORD` (or a `~/.netrc` entry for
`urs.earthdata.nasa.gov`). Test with `.venv\Scripts\python pipeline\fetch_imerg.py`.

**Demo:** Live tab → *Start simulated storm*: three simulated gauges + one soil probe report every 5 s and climb to
the chosen peak in ~50 s; the map, district levels, roads and alerts update by themselves. All labelled SIMULATED.

## Exports and API docs

System tab → Downloads: risk grids (GeoJSON/CSV), districts, village priority, blocked roads - every file records
whether a simulation was active. The full API list is generated from code: [docs/api/endpoints.md](docs/api/endpoints.md)
(`.venv\Scripts\python scripts\export_openapi.py`). Overall documentation: [docs/PROJECT_DOCUMENTATION.md](docs/PROJECT_DOCUMENTATION.md).

## Field sensors

Register a device (officer; Live tab or API) - the key is shown **once** and stored hashed:
```http
POST /api/sensors            {"sensor_id": "RG-GANGTOK-1", "sensor_type": "rain_mm", "lon": 88.61, "lat": 27.33}
-> {"api_key": "lews_..."}
POST /api/ingest/readings    X-Sensor-Key: lews_...
[{"value": 12.5}]                                  (optional: "ts": "2026-11-16T15:20:00+05:30")
```
| `sensor_type` | Meaning | In the risk model |
|---|---|---|
| `rain_mm` | mm since the previous report (tipping bucket); summed over the last 24 h | today's rain ≥ value, full within 10 km, 0 at 20 km |
| `rain_mm_24h` | rolling 24 h total reported by the gauge | same |
| `soil_moisture` | m³/m³ (values > 1 read as %) | replaces model saturation, full within 5 km, 0 at 10 km |
| `tilt_deg`, `piezometer_kpa`, `other` | stored and shown | no (no validated thresholds) |

Readings expire after 24 h; real readings are replayed from the DB after a restart; real sensors are ignored
during a historical replay. Officers may also post with their login token (readings then default to `simulated`).
