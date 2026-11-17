# Architecture

## System overview

```mermaid
flowchart LR
  subgraph Sources["Open data (downloaded once, cached)"]
    GLC[NASA Global Landslide Catalog]
    IMD[IMD 0.25° daily rainfall 2005-2025]
    DEM[Copernicus DEM GLO-90]
    WC[ESA WorldCover 2021]
    OSM[OSM Geofabrik extracts]
    OM[Open-Meteo ERA5 + forecast]
  end
  subgraph Pipeline["pipeline/ (Python)"]
    F[build_features.py<br/>slope, relief, TWI, land cover, rain climatology]
    R[build_rain.py<br/>rain cube + percentile tables]
    RD[build_roads.py<br/>noded road graph, hubs, villages, hospitals]
    BM[build_basemap.py<br/>hillshade PNG + GeoJSON layers]
  end
  subgraph ML["ml/"]
    SUS[train_susceptibility.py<br/>XGBoost + spatial CV + SHAP]
    BT[backtest.py<br/>trigger calibration + Sikkim backtest]
    RISK[risk.py<br/>dynamic risk formula]
  end
  subgraph Backend["backend/ FastAPI :8000"]
    ENG[Engine<br/>rain state, simulation, risk per cell, district roll-up]
    NET[Network<br/>NetworkX rerouting, village priority]
    AL[Alert engine<br/>threshold, de-dup, cooldown, i18n]
    SCH[APScheduler tick]
    DB[(SQLite)]
    API[REST API]
  end
  subgraph Client["frontend/ React PWA"]
    MAP[MapLibre map]
    PAN[Panels: overview, simulate, roads, priority, report, system]
    SW[Service worker cache]
    IDB[(IndexedDB report queue)]
  end
  GLC & DEM & WC & IMD --> F --> SUS --> ENG
  IMD --> R --> ENG
  OSM --> RD --> NET
  OM --> ENG
  SUS --> BT --> RISK --> ENG
  DEM --> BM --> MAP
  ENG --> NET --> AL --> DB
  SCH --> ENG
  SENSORS[Sensors / gauges<br/>POST /api/ingest/readings] --> API
  API <--> ENG & NET & AL & DB
  API <--> PAN
  MAP --- PAN
  PAN --> IDB --> API
  SW -. caches .- MAP
  AL --> SMS[Mock SMS outbox<br/>Twilio optional]
```

## Risk computation per cell

```mermaid
flowchart LR
  S[Susceptibility rank 0-1<br/>XGBoost, NER percentile] --> X((×))
  RAIN[Daily rain last 14 d<br/>observed or proxy + simulated + gauges] --> W[1/3/7/14-day totals]
  W --> P[Percentile vs pixel's<br/>2005-2024 IMD history]
  P --> T[trigger = max over windows<br/>trig_f = clip((trigger-0.95)/(0.995-0.95))]
  T --> X
  SM[Soil saturation<br/>ERA5 or neutral] --> X
  X --> SC[score = √sus × trig_f × (1+0.3(sat-0.5))]
  SC --> L{Low / Moderate ≥0.295 /<br/>High ≥0.87 / Severe ≥0.99}
  L --> D[District level = highest level reached<br/>by ≥ max(2, 2 %) of cells]
  D --> A[Alert if ≥ High<br/>de-dup 6 h, escalation immediate]
  L --> RO[Road edge blocked if any crossed cell ≥ High]
```

## Database (SQLite, `data/app.db`)

Static/derived geodata (grids, features, susceptibility, road graph) are files in `data/processed/` loaded into memory;
the database holds only transactional records.

```mermaid
erDiagram
  USERS ||--o{ REPORTS : submits
  USERS ||--o{ ALERTS : acknowledges
  ALERTS ||--o{ OUTBOX : "delivered as"
  SUBSCRIBERS ||--o{ OUTBOX : receives
  USERS {
    int id PK
    text username UK
    text pw_hash
    text role "citizen | officer | admin"
    text full_name
    text district
    text lang
  }
  ALERTS {
    int id PK
    text created_at
    text district
    text state
    int level "0-3"
    int prev_level
    text kind "alert | escalate | clear"
    text messages "JSON: 6 languages"
    int simulated
    text scenario "JSON"
    text acknowledged_by
    text acknowledged_at
  }
  OUTBOX {
    int id PK
    int alert_id FK
    text created_at
    text channel "sms"
    text recipient
    text lang
    text body
    text status "mock-sent | sent-twilio | error"
  }
  SUBSCRIBERS {
    int id PK
    text name
    text phone
    text district
    text lang
    int demo
  }
  REPORTS {
    int id PK
    text client_uuid UK "idempotent offline sync"
    text username
    text role
    real lon
    real lat
    real accuracy_m
    text rtype
    text severity
    text note
    text photo
    text created_at "device time"
    text received_at "server time"
    text status "pending | approved | rejected"
    text reviewed_by
  }
  READINGS {
    int id PK
    text sensor_id
    text sensor_type
    real lon
    real lat
    real value
    text unit
    text ts
    int simulated
  }
  SETTINGS {
    text key PK
    text value "JSON"
  }
```

## Key API endpoints

| Method | Path | Role | Purpose |
|---|---|---|---|
| GET | `/api/health` | – | component checks for the health panel |
| GET | `/api/risk/{N\|S}` | – | per-cell score / level / susceptibility arrays (+ projected level) |
| GET | `/api/cell/{id}` | – | explanation: SHAP top-5, rain windows vs percentiles, 14-day series, forecast |
| GET | `/api/districts` | – | district roll-up |
| POST | `/api/simulate`, `/api/simulate/reset`, `/api/replay`, `/api/live` | officer | scenarios |
| GET | `/api/alerts`, `/api/outbox` | –, officer | alert feed, mock SMS |
| GET | `/api/roads`, `/api/connectivity`, `/api/route` | – | road levels, HQ status + routes |
| GET | `/api/villages/priority` | – | ranked settlements |
| POST | `/api/reports` | citizen | field report (multipart, idempotent on `client_uuid`) |
| POST | `/api/reports/{id}/review` | admin | approve / reject |
| POST | `/api/ingest/readings` | sensor key or officer | sensor readings (instant recompute + SSE push) |
| POST | `/api/sensors` | officer | register a sensor, returns its key once |
| GET | `/api/sensors` | public | sensors with current values |
| GET | `/api/realtime` | public | freshness of every real-time input |
| POST | `/api/demo/reset` | admin | reset demo state |
