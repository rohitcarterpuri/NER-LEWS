# Demo script (5-7 minutes) - NER Landslide Early Warning System

**Before you start (2 min, backstage)**
1. `.\make seed` then `.\make demo` → wait for `Uvicorn running on http://0.0.0.0:8000`.
2. Open Chrome at http://localhost:8000/app/ **once while the server is up** (this primes the offline cache). The project page is at http://localhost:8000.
3. Log in as **admin / admin123** (top right → "admin" quick button).
4. System tab → all health chips green except `forecast cached` (Open-Meteo forecast was rate-limited; see DECISIONS D15).
5. Close other tabs; zoom browser to 100 %. Turn Wi-Fi OFF to prove it runs offline.

---

### 1. The problem and the NER-wide picture (45 s)
*Click **NER** → toggle **Susceptibility**.*

> "North-East India sees hundreds of rainfall-triggered landslides every monsoon. Our system has two layers.
> First, *where* slopes are prone: an XGBoost model on 9,527 grid cells (5 km) across all 8 states, trained on
> NASA's Global Landslide Catalog with terrain from the Copernicus DEM, ESA land cover and IMD rainfall climatology."

Point at: dark blue = high susceptibility (Indo-Burman ranges, Sikkim, Meghalaya edges), light = Brahmaputra plains.

> "We validated honestly with **spatial block cross-validation**: ROC-AUC **0.82** vs 0.78 for logistic regression
> and 0.62 for slope alone. Random CV would have claimed 0.86 - that is leakage, so we don't report it as our score."

### 1b. It is live (20 s)
*Point at the header chip* (`LIVE · updated … ago`) *→ toggle **+3 day forecast**.*

> "When online, the system pulls the full weather picture every 6 hours and an hourly nowcast, with no API key,
> and field sensors push readings that reach this screen in under a second. This chip always names the freshest
> source and how old it is - offline it says so."

*Optional (40 s): **Live** tab → **Start simulated storm**. Watch the gauge values climb every 5 s, cells turn
red around Gangtok/Mangan/Kalimpong and SIMULATED alerts pop up - no reload. Switch it off afterwards.*

(If the chip shows `ERA5` / `STALE`, say: "the free weather API is rate-limited today, so it is showing the last
good data and labelling its age." Do not claim live data.)

### 2. Drill into the Sikkim pilot (30 s)
*Toggle **Risk now** → click **Sikkim pilot**.*

> "Second layer: *when*. Risk = susceptibility × how extreme the last 1/3/7/14 days of rain are **for that exact
> location** × soil moisture. Right now it is the dry season, so everything is green. Purple rings are documented landslides."

*Click a cell near Gangtok* → card on the right.

> "Every cell explains itself: SHAP factors for susceptibility, rainfall vs this pixel's own 95th/99th percentiles."

(Honest note if asked: "built-up area" being a strong SHAP driver reflects that landslides get *reported* near towns
- we disclose this reporting bias.)

### 3. Simulate heavy rainfall → risk rises → alert (60 s)
*Simulate tab → target **NH10 Teesta valley** → 150 mm/day × 3 days → **Run simulation**.*

> "This is a simulated cloudburst over the NH10 Teesta valley - clearly labelled SIMULATED everywhere."

Point at: red/orange cells appear; top bar shows **SIMULATED DATA**; alerts **pop up instantly** (server push) - click
"Notify me" beforehand to also get a desktop notification.
*Overview tab* → High alerts for **Kalimpong** and **Darjeeling**.

*Click **Run simulation** again (same values)* → snackbar shows no new alerts.
> "De-duplication: same situation inside the 6-hour cooldown, so nobody gets spammed."

*Slide to **250 mm/day** → Run simulation* → **Kalimpong escalates to Severe** immediately.
> "Escalation bypasses the cooldown. When the rain clears, an all-clear notice is logged."

### 4. Multilingual alert (20 s)
*Language selector → **नेपाली** (Nepali), then **বাংলা** / **हिन्दी** / **Mizo**.*

> "Templates in English, Hindi, Assamese, Bengali, Nepali and Mizo; each subscriber gets SMS in their language.
> SMS is a mock outbox in the demo (System tab) - Twilio plugs in with one environment variable.
> Translations are flagged for native-speaker review."

### 5. Roads flagged and rerouted (45 s)
*Roads tab* (map stays on the Teesta valley).

> "Road segments crossing High/Severe cells are flagged blocked - red dashes on NH10. NetworkX re-routes every
> district HQ to the Siliguri gateway: Gangtok **110 → 147 km** detour, Kalimpong **66 → 101 km**,
> Darjeeling unaffected. Blue lines are the alternate routes."

*Optional (30 s): Roads tab → **Report a road…** → click a road segment → **Open: seen passable** → Submit.*
> "The model can be wrong, so the officer on the ground has the last word: a road reported open (or blocked by
> debris) overrides the model for routing at once, and village priority recomputes. Reports expire, carry the
> officer's name, and are ignored when we replay a past date."

### 6. Village priority (30 s)
*Priority tab.*

> "Who needs help first? Priority = max(landslide risk, loss of road access) × population × hospital remoteness.
> Teesta Bazaar and Melli top the list - not because the slope above them failed, but because they lost
> two-thirds more travel distance. Population is from OSM, estimated where missing (marked *)."

### 6b. Export for GIS (15 s)
*System tab → Downloads → "Risk grid Sikkim (GeoJSON)".*
> "Officials can take the current risk picture straight into QGIS or Excel; every file says whether it was simulated."

### 7. Offline field report → sync → approval (60 s)
*Log out → log in as **citizen**. Report tab → toggle **Force offline** (or DevTools → Network → Offline).*
*Pick on map → type "road blocked" → add a photo → Submit.*

> "Field staff are often out of coverage. The report is saved on the phone (IndexedDB queue)."

Show "Offline queue on this device (1)". Turn Force offline **off** → **Sync now** → queue empties.
*Log in as admin → Report tab → Pending review → Approve* → purple dot appears on the map.

### 8. Real history, honest numbers (45 s)
*Simulate tab → **Past landslides: did the model warn?** → find **2010-08-19** (or Ctrl K → "2010-08-19") → **Replay**.*
The map flies to the event and rings it; the card says **backtest HIT · Kalimpong on this day: High**.

> "Same corridor, real IMD rainfall on 19 Aug 2010 - NASA's catalogue records NH31A (today's NH10) near Teesta Bazar
> blocked, cutting off Sikkim and Kalimpong. Our system raises Kalimpong to High that day."

> "Across 10 years of Sikkim/Darjeeling (112 documented events, never used for training) we catch **46 %** of events
> on the day or day before, with about **19 alert-days per district per year**. Every one of the 112 - hits *and*
> misses - is in this list; pick any to replay it." *(Click **Misses** to show you are not hiding them.)* A plain rain-only rule with the same
> alert budget catches 40 %. So: honest, useful screening - not a perfect predictor. Most misses are events reported
> with 25-50 km location error, or local cloudbursts that 25 km gridded rainfall can't see."

*Click **Current** to return; System tab → **Reset demo**.*

### Close (15 s)
> "Everything you saw ran on this laptop with Wi-Fi off: open data only, no API keys, one command - `make demo`."

---

## Backup lines for questions
- **Why not real sensors?** None available to us. Any gauge can be registered in the Live tab and push with its own key; reading → screen is ~0.8 s. The storm feed uses the identical path and is labelled SIMULATED.
- **Is it really real-time?** Sensors: ~1 s. Weather models: hourly at best (that is how often they update). Satellite: 4-5 h behind (NASA processing). We show each latency rather than claim "instant" for everything.
- **Why is FAR so high?** NASA GLC records only reported, mostly damaging landslides; many "false alarms" are probably unreported slides. It is an upper bound.
- **Why 5 km cells?** GLC locations are accurate to 1-50 km; finer cells would be false precision.
- **Forecast?** Implemented ("+3 day forecast" toggle) using Open-Meteo; disabled offline / when the free API is rate-limited.
