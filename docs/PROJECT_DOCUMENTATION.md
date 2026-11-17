# NER Landslide Early Warning System — Project Documentation

**Problem statement:** SIH 26001 (MDoNER), AI-Based Early Warning and Landslide Risk Monitoring System in the North Eastern Region.
**Scope:** all 8 NE states on a 0.05° grid; detailed pilot in Sikkim plus the Darjeeling–Kalimpong hills on a 0.02° grid.

> **How to read this.** Claims are tagged:
> - **[V] Verified**: read from code or produced by a command in this repo.
> - **[I] Inferred**: a reasoned conclusion that has not been proven.
> - **[U] Unknown**: cannot be established from the repository.
>
> If the code disagrees with this file, the code wins.
>
> Companion files:
> - [DECISIONS.md](../DECISIONS.md): every shortcut and its limitation
> - [results/README.md](results/README.md): metrics
> - [architecture.md](architecture.md): diagrams
> - [api/endpoints.md](api/endpoints.md): generated from code

---

## 1. What the system does

| Capability | How | Status |
|---|---|---|
| Landslide susceptibility | XGBoost on 18 terrain, land-cover and rain-climatology features; spatial block CV | [V] `ml/train_susceptibility.py` |
| Rain-triggered dynamic risk | Percentile of 1/3/7/14-day rain vs the pixel's own IMD 2005–2024 history × √susceptibility × soil factor | [V] `ml/risk.py` |
| **Live predictions** | Open-Meteo forecast API (past 13 days + today + 3-day forecast), every 6 h, plus an hourly nowcast (0.5° subsample) for today's rain | [V] observed against the real API on 2026-11-16 (565/565 and 141/141 points) |
| **Real-time sensors** | Registered gauges / soil probes push readings with a per-device key; debounced recompute; SSE `risk` push | [V] measured 0.8-0.9 s reading → browser on the dev laptop (`backend/app/realtime.py`) |
| **Satellite rain** | NASA GPM IMERG Early (half-hourly, ~4-5 h latency), last 24 h as a floor for today | [V] observed end-to-end on 2026-11-16: 48/48 half-hours, 565/565 pixels, 4.6 h latency; first fetch ~8 min, later ones only fetch new half-hours |
| Alerts | District threshold → 6-language templates. De-dup, 6 h cooldown, escalation, all-clear. Mock SMS outbox; in-app feed with **SSE push** and browser notifications | [V] `backend/app/alerts.py`, `/api/alerts/stream` |
| Roads | Segments in High/Severe cells are blocked; NetworkX reroutes district HQs to the Siliguri gateway | [V] `backend/app/network.py` |
| Officer road reports | Officer marks a segment blocked (debris) or open; overrides the model for routing and village priority; expires; ignored in replay; `simulated` by default for manual entries | [V] `network.load_overrides`, `/api/roads/overrides`, `tests/test_roads.py`, browser-checked |
| Emergency priority | max(landslide risk, access loss) × population × hospital remoteness | [V] `network._prioritise` |
| Field reports | PWA with IndexedDB offline queue; idempotent sync on `client_uuid`; admin approval | [V] browser-tested (`scripts/cdp.py`) |
| GIS exports | GeoJSON/CSV for the risk grids, districts, village priority and blocked roads, each carrying a `simulated` flag | [V] `backend/app/exports.py` |
| History | 534 NASA GLC events (2007–2016) as a map layer; replay of any date 2005–2025 with real IMD rain. Event explorer: all 112 Sikkim-pilot backtest events with HIT/miss, filters, one-click replay, replayed day's events ringed on the map | [V] |
| Risk at my location | GPS or map click → nearest cell → level + advice in the chosen language | [V] `/api/point` |
| Demo | `make demo`, seeded users, reset, guided walkthrough, health panel; fully offline after first load | [V] |

## 2. Architecture (summary)

- **Shape:** a single process. FastAPI serves the JSON API **and** the built PWA on `127.0.0.1:8000` [V].
- **Memory vs database:**
  - Static geodata (grids, features, susceptibility, road graph) lives **in memory**, loaded from `data/processed`.
  - Transactional data (users, alerts, outbox, reports, readings, settings, risk snapshots) lives in **SQLite** (`data/app.db`) [V].
- **Background jobs** (APScheduler):
  - `tick`: every `LEWS_TICK_S` seconds (60 in demo). Recomputes risk and alerts (sensor readings age out after 24 h).
  - `weather_refresh` (`LEWS_LIVE_REFRESH_MIN`, default 360), `nowcast_refresh` (`LEWS_NOWCAST_MIN`, 60), `imerg_refresh` (`LEWS_IMERG_MIN`, 30, only with Earthdata credentials). Each also runs once at startup unless its cached file is younger than its interval [V].
  - `recompute-worker` thread: coalesces sensor-triggered recomputes (`LEWS_DEBOUNCE_S`, 0.3 s); `sim-feed` thread: simulated storm feed every `LEWS_SIM_FEED_S` (5 s) when switched on [V].
- **Concurrency:** all recomputation runs under one lock (`recompute_and_alert`), so scheduler ticks and API-triggered simulations cannot interleave [V].
- **Frontend:** React + MapLibre (all layers are local files, no tile server) + MUI. The service worker caches the shell, basemap and API GETs; streams and exports are excluded from caching [V].
- **Diagrams:** [architecture.md](architecture.md).

## 3. Data sources

| Data | Use | Access | Freshness |
|---|---|---|---|
| NASA Global Landslide Catalog (legacy export) | Labels, backtest, history layer | open CSV | 2007–2016 [V] |
| IMD 0.25° gridded daily rain | Climatology, percentile tables, replay | `imdlib`, no login | 2005–2025 [V] |
| Copernicus DEM GLO-90 | Slope, relief, curvature, aspect, TWI | AWS open bucket | static [V] |
| ESA WorldCover 2021 | Land-cover fractions | AWS open COG | static [V] |
| OpenStreetMap (Geofabrik NE-zone + eastern-zone) | Roads, settlements, hospitals, districts | open PBF | snapshot 2026-11-15 [V] |
| Open-Meteo forecast API | **Live** rain + soil moisture + 3-day forecast; hourly nowcast | no key, free 10 000 calls/day (budgeted) | every 6 h (all pixels) + hourly (subsample) [V] |
| NASA GPM IMERG Early V07 (GES DISC) | Observed satellite rain, last 24 h | free Earthdata login | half-hourly, ~4-5 h latency [V] |
| Field sensors | Rain gauges, soil moisture (tilt/piezometer stored only) | per-device API key | push, ~1 s [V] |
| Open-Meteo archive (ERA5) | Fallback "recent" snapshot; backtest soil moisture | no key | snapshot to 2026-11-09 [V] |

**Source order for "now"** (`engine.set_live`) [V]:
1. Live file, if it is ≤ 7 days old (shown as STALE when older than 6 h). In this mode, today's rain is then
   updated by the hourly nowcast (if newer than the live file), floored by IMERG's last 24 h (if ≤ 30 h old),
   and by rain sensors within 20 km.
2. ERA5 snapshot.
3. Labelled IMD 2025 proxy.

The header chip always states which source is in use and how old it is.

## 4. Key business rules [V]

**Risk score**
- `score = √(susceptibility rank) × clip((trigger − 0.95)/(0.995 − 0.95), 0, 1) × (1 + 0.3 (saturation − 0.5))`
- Levels: Moderate ≥ 0.295, High ≥ 0.87, Severe ≥ 0.99. These were calibrated on non-pilot events so that ordinary monsoon days are flagged High ≤ 5%.

**District level:** the highest level reached by at least max(2, 2% of the district's cells).

**Alerts**
- Raised when the district level is High or above.
- A duplicate within 6 h is suppressed.
- An escalation is sent immediately.
- An all-clear is logged once when the level drops.
- Status lifecycle: active → acknowledged (officer) → resolved (admin).

**Roads:** an edge is blocked if any cell it crosses is High or above. Moderate cells add a 50% travel penalty. An active officer report overrides this: *blocked* always blocks; *open* removes the block and the penalty (DECISIONS D45).

**Labelling:** simulated data is flagged `simulated` everywhere — API, alerts, SMS text, exports and UI.

## 5. Security controls

| Control | Where | Status |
|---|---|---|
| PBKDF2 password hashes, HS256 JWT, roles citizen < officer < admin | `backend/app/auth.py` | [V] |
| Login throttle (10/min/IP) | `main._login_throttle` | [V] tested |
| CSP: `script-src 'self'`; plus nosniff, frame-deny and referrer headers | `main.security_and_limits` | [V] browser-checked, no violations |
| Request body limit 10 MB (413); generic 500 with `error_id` (traceback in log only) | same middleware | [V] tested |
| Escaping of untrusted text in map popups (citizen notes, OSM names) | `MapView.esc` | [V]; was an XSS bug before 2026-11-15 |
| Upload path traversal guard | `/api/uploads/{name}` | [V] |
| Not production-grade: default JWT secret, seeded demo passwords, no HTTPS, no account management | — | [V] (DECISIONS D22) |

## 6. Testing [V]

`.\make test` runs **49 tests** in 6 files:

| File | Covers |
|---|---|
| `test_core.py` | Percentile maths, risk monotonicity, alert de-dup/cooldown/escalation/all-clear, rerouting |
| `test_api.py` | Roles, simulate → alert flow, offline-report idempotency, sensor ingest |
| `test_live.py` | Live payload parsing; failed or partial refresh never overwrites good data; engine prefers fresh live data and ignores data older than 7 days. All offline, with faked API responses |
| `test_api_extras.py` | Exports and the simulated flag, SSE stream, resolve permissions, login throttle, risk-at-point, event layers, security headers, body limit |
| `test_realtime.py` | Sensor-key ingest → instant recompute, rain/soil-moisture sensor rules and expiry, sensors ignored in replay, manual posts default to simulated, simulated storm feed, hourly nowcast and IMERG overlays (parsing, call budget, credentials, retries), realtime status, JWT secret persistence |
| `test_roads.py` | Officer road reports: nearest segment, blocked report reroutes, open report lifts a model block, permissions, replay ignores reports, expiry |

Browser checks, using `scripts/cdp.py` and `scripts/ui_smoke.ps1` in headless Chrome:
- the offline queue syncs on reconnect
- the app reloads with the network off
- an SSE alert arrives without a page refresh
- no CSP violations

## 7. Troubleshooting (quick)

| Symptom | Cause → fix |
|---|---|
| Header shows `ERA5 · data to …` or `STALE` | Live refresh is failing. Check System → Health. The usual cause is the Open-Meteo daily quota or no internet. The full refresh retries every 6 h and the nowcast every hour; officers can also press Refresh in the Live tab. |
| "+3 day forecast" toggle disabled | No live forecast cached yet (same cause as above). |
| No push alerts | Behind a proxy that buffers SSE. The app falls back to 20 s polling automatically. |
| Map blank after a rebuild | Stale service worker: hard-reload (Ctrl+Shift+R). |

Full list: [failure-checklist.md](failure-checklist.md).

## 8. Known limitations (top items; full list in DECISIONS.md)

1. Susceptibility labels come from a reported-events catalogue (2007–2016) with 1–50 km location error and road/town reporting bias. Sikkim hold-out ROC-AUC is 0.70 [V].
2. Backtest POD is 0.46 at about 19 alert-days per district per year. False-alarm ratio is high and is an upper bound, because of under-reporting [V].
3. Live rain comes from a weather model (Open-Meteo), not from rain gauges. Percentiles are computed against IMD history, so source bias is possible [I].
4. Forecast-model soil moisture (3–9 cm) is not the ERA5 0–7 cm layer used in the backtest; saturation bounds are heuristic [V].
5. Population figures are partly estimated by place type. Translations are pending native review [V].

## 9. Unknown / to be verified by the team

- [U] End-to-end live refresh against the real API (blocked by quota on build day; expected to succeed after the daily reset). Check `GET /api/health` → `live_data.last_result.ok`.
- [U] Real-world performance of the forecast-based "+3 day" projection: never backtested, because no archived forecasts are available.
- [U] Licences and attribution text required by each data provider for publication (OSM ODbL attribution is shown in the map).
- [U] Accuracy of non-English alert text (native-speaker review needed).
