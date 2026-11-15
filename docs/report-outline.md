# Project report - outline (fill from docs/results, DECISIONS.md, architecture.md)

**Title:** AI-Based Early Warning and Landslide Risk Monitoring System for the North Eastern Region (MDoNER PS 26001)

1. **Introduction** - landslide burden in NER (cite NDMA / GSI landslide atlas figures you verify yourself); why
   rainfall-triggered; gaps: no region-wide open early-warning view, poor last-mile connectivity info.
2. **Objectives** - susceptibility mapping; rainfall-triggered dynamic risk; alerting in local languages; road
   connectivity and emergency prioritisation; offline-capable field reporting.
3. **Literature review** (suggested anchors - verify each citation before use)
   - NASA LHASA (Kirschbaum & Stanley 2018, *Earth's Future*): susceptibility × antecedent-rain nowcast - our design basis.
   - Global Landslide Catalog (Kirschbaum et al. 2010, 2015) - data and its reporting bias.
   - Rainfall thresholds in the Himalaya (e.g. Dahal & Hasegawa 2008; Darjeeling/Sikkim studies) - percentile vs ID thresholds.
   - ML susceptibility (XGBoost/RF) and the importance of **spatial cross-validation** (e.g. Brenning 2012).
4. **Data** - table of sources (README "Data sources"), coverage, resolution, licence; what was cached; fallbacks (DECISIONS D2-D6, D13-D15, D20).
5. **Methodology**
   5.1 Grid design and feature engineering (terrain, TWI, land cover, rain climatology) - `pipeline/build_features.py`
   5.2 Susceptibility model, negative sampling, spatial block CV, baselines, SHAP - `ml/train_susceptibility.py`
   5.3 Dynamic risk formula and calibration with an alert-fatigue constraint - `ml/risk.py`, `ml/backtest.py`
   5.4 Alert engine: district roll-up, de-dup, cooldown, escalation, templates (6 languages)
   5.5 Road network, rerouting, district connectivity, village prioritisation formula
   5.6 Field reporting PWA: IndexedDB queue, idempotent sync, approval workflow, roles
6. **System design** - architecture + risk flow + ER diagrams (`docs/architecture.md`), API table, tech stack and why.
7. **Results** - `docs/results/README.md`: susceptibility table + ROC/PR, CV comparison, SHAP, map; trigger
   calibration histogram; Sikkim backtest table + timeline + event list; ablations (no SM / no susceptibility / rain-only).
8. **Discussion** - reporting bias (built-up SHAP, slope below chance in Sikkim), modest backtest skill, why FAR is an
   upper bound, coarse rainfall vs cloudbursts, value as regional screening + decision support.
9. **Limitations** - copy and condense DECISIONS.md (D1-D23): simulated feed, proxy current conditions, missing forecast
   offline, estimated populations, heuristic road-blocking and soil-wetting rules, translations pending review, demo-grade auth.
10. **Future work** - real gauges/IoT via the ingestion API; IMD/ISRO near-real-time rain (GPM IMERG); slope-unit
    modelling with 30 m DEM + InSAR; photo classifier for field reports; Web Push; native-reviewed translations;
    PostGIS + multi-user deployment; event inventory from state disaster departments to reduce bias.
11. **Conclusion**
- **Appendices** - API list, test list, demo script, screenshots (take from the running app).
