# API endpoints (generated from code by scripts/export_openapi.py - do not edit by hand)

| Method | Path | Summary |
|---|---|---|
| GET | `/api/alert-preview` | Alert Preview |
| GET | `/api/alert-settings` | Get Alert Settings |
| POST | `/api/alert-settings` | Set Alert Settings |
| GET | `/api/alerts` | List Alerts |
| GET | `/api/alerts/stream` | Server-Sent Events: `alert` for each new alert row and `risk` whenever risk is recomputed (sensor reading, |
| POST | `/api/alerts/{aid}/ack` | Ack |
| POST | `/api/alerts/{aid}/resolve` | Resolve |
| POST | `/api/auth/login` | Login |
| GET | `/api/auth/me` | Me |
| GET | `/api/backtest-events` | Backtest Events |
| GET | `/api/cell/{cell_id}` | Cell |
| GET | `/api/connectivity` | Connectivity |
| POST | `/api/demo/reset` | Demo Reset |
| GET | `/api/districts` | Districts |
| GET | `/api/districts/{name}/history` | District History |
| GET | `/api/events` | All NASA Global Landslide Catalog events (2007-2016) inside the NER study region. |
| GET | `/api/export/districts.csv` | Districts Csv |
| GET | `/api/export/meta` | Meta |
| GET | `/api/export/risk.csv` | Risk Csv |
| GET | `/api/export/risk.geojson` | Risk Geojson |
| GET | `/api/export/villages.csv` | Villages Csv |
| GET | `/api/health` | Health |
| POST | `/api/ingest/readings` | Sensor push. Auth: X-Sensor-Key (device; readings are bound to that sensor) or an officer/admin token. |
| POST | `/api/live` | Live |
| GET | `/api/meta` | Meta |
| GET | `/api/outbox` | Outbox |
| GET | `/api/point` | 'Is my location at risk?' - nearest cell (Sikkim pilot grid if inside it, else NER grid) + advice. |
| GET | `/api/readings` | Readings |
| GET | `/api/realtime` | Freshness of every input: weather model refresh, hourly nowcast, IMERG satellite, sensors, last recompute. |
| POST | `/api/realtime/refresh/{feed}` | Run one feed now in the background (weather ~3-4 min, nowcast ~30 s, IMERG ~1 min first time). |
| POST | `/api/replay` | Replay |
| POST | `/api/reports` | Create Report |
| GET | `/api/reports` | List Reports |
| POST | `/api/reports/{rid}/review` | Review |
| GET | `/api/risk/{grid}` | Risk |
| GET | `/api/roads` | Per-edge risk levels aligned with /data/roads_sikkim.geojson feature ids. |
| GET | `/api/roads.geojson` | Full GeoJSON of flagged road segments (for GIS export). |
| GET | `/api/roads/nearest` | Pilot road segment nearest to a map point (used to pick the segment for an officer road report). |
| GET | `/api/roads/overrides` | Active officer road reports (blocked / clear) with segment geometry. Ignored during a historical replay. |
| POST | `/api/roads/overrides` | Officer road report: 'blocked' (debris seen) blocks the segment regardless of the model; 'clear' (seen open) |
| DELETE | `/api/roads/overrides/{eid}` | Delete Road Override |
| GET | `/api/route` | Route |
| POST | `/api/sensors` | Register (or re-key) a field sensor. The API key is returned ONCE; the device sends it as X-Sensor-Key. |
| GET | `/api/sensors` | Registered sensors + every sensor currently feeding the model (incl. simulated feed), with live values. |
| POST | `/api/sim-feed` | Sim Feed |
| POST | `/api/simulate` | Simulate |
| POST | `/api/simulate/reset` | Sim Reset |
| GET | `/api/uploads/{name}` | Upload |
| GET | `/api/villages/priority` | Villages |
| GET | `/{path}` | / is the project page; /app/... is the dashboard PWA (its client-side routes fall back to app/index.html). |
