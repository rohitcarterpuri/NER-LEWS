# API endpoints (generated from code by scripts/export_openapi.py - do not edit by hand)

| Method | Path | Summary |
|---|---|---|
| GET | `/api/alert-preview` | Alert Preview |
| GET | `/api/alert-settings` | Get Alert Settings |
| POST | `/api/alert-settings` | Set Alert Settings |
| GET | `/api/alerts` | List Alerts |
| GET | `/api/alerts/stream` | Server-Sent Events: pushes each new alert as it is written (polls the DB every 2 s, so it also sees alerts |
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
| POST | `/api/ingest/readings` | Ingest |
| POST | `/api/live` | Live |
| POST | `/api/live/refresh` | Fetch fresh Open-Meteo data now (takes ~3-4 min for all NER pixels because requests are paced). |
| GET | `/api/meta` | Meta |
| GET | `/api/outbox` | Outbox |
| GET | `/api/point` | 'Is my location at risk?' - nearest cell (Sikkim pilot grid if inside it, else NER grid) + advice. |
| GET | `/api/readings` | Readings |
| POST | `/api/replay` | Replay |
| POST | `/api/reports` | Create Report |
| GET | `/api/reports` | List Reports |
| POST | `/api/reports/{rid}/review` | Review |
| GET | `/api/risk/{grid}` | Risk |
| GET | `/api/roads` | Per-edge risk levels aligned with /data/roads_sikkim.geojson feature ids. |
| GET | `/api/roads.geojson` | Full GeoJSON of flagged road segments (for GIS export). |
| GET | `/api/route` | Route |
| POST | `/api/sim-feed` | Sim Feed |
| POST | `/api/simulate` | Simulate |
| POST | `/api/simulate/reset` | Sim Reset |
| GET | `/api/uploads/{name}` | Upload |
| GET | `/api/villages/priority` | Villages |
| GET | `/{path}` | Spa |
