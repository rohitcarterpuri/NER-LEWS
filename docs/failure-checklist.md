# Demo failure points - checklist and fixes

| # | Symptom | Likely cause | Fix (fast) |
|---|---|---|---|
| 1 | `.\make demo` → "port 8000 already in use" | old server still running | PowerShell: `Get-NetTCPConnection -LocalPort 8000 \| % { Stop-Process -Id $_.OwningProcess -Force }` then rerun |
| 2 | `.\make` not recognised | running from wrong folder / cmd vs PowerShell | `cd` to project root; PowerShell needs `.\make demo` (with `.\`) |
| 3 | Browser shows old UI after a rebuild | service worker serves cached app | Ctrl+Shift+R, or DevTools → Application → Service workers → Unregister |
| 4 | Map is blank grey | WebGL disabled / very old GPU driver | Use Chrome; `chrome://gpu` should show WebGL hardware accelerated |
| 5 | Map loads but no coloured cells | `/data/*.geojson` missing | `.venv\Scripts\python pipeline\build_basemap.py` |
| 6 | "Road network unavailable" | `data/processed/roads_sikkim_edges.gpkg` missing | `.venv\Scripts\python pipeline\build_roads.py` (needs the OSM PBFs in data/raw/osm) |
| 7 | Simulate button disabled | not logged in as officer/admin | Log in (top right) → `admin` |
| 8 | Simulation fires no new alert | same district already alerted inside cooldown (correct de-dup behaviour) | System → **Reset demo** (admin), then simulate again |
| 9 | Field report stays in queue after going online | token expired (12 h) or server down | Log in again → Report tab → **Sync now** |
| 10 | Offline reload shows blank page | the page was never opened online after the last build | Open once with the server running, then go offline |
| 11 | Hindi/Bengali text shows boxes | missing Indic fonts on the machine | Windows has Nirmala UI by default; otherwise install Noto Sans Devanagari/Bengali |
| 12 | `pytest` fails with "database is locked" | server running on the same DB | tests use a temp DB; if it persists, stop the server and rerun `.\make test` |
| 13 | Laptop sleeps mid-demo | power settings | Set "never sleep" while plugged in; keep charger connected |
| 14 | Projector resolution too small | layout | Browser zoom 90 %; the UI is responsive down to phone width |

## 60-second pre-flight
1. `.\make test` → 13 passed.
2. `.\make seed` → `.\make demo`.
3. http://localhost:8000 → System tab: api / database / engine / road network / susceptibility model / frontend built / basemap layers / scheduler all ✔.
4. Simulate NH10 Teesta valley 150 × 3 → Kalimpong + Darjeeling High alerts appear → **Reset demo**.
5. Wi-Fi off → reload page → app still loads (OFFLINE chip).
