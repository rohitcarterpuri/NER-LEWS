# Results summary

All numbers are produced by scripts in `ml/` from the data in `data/processed/`; re-run with `.\make train` and
`.\make backtest`. Nothing here was tuned on the test data. Detailed tables:
[susceptibility_metrics.md](susceptibility_metrics.md) · [backtest_sikkim.md](backtest_sikkim.md).

## 1. Susceptibility model (where are slopes prone?)

- Unit: 0.05° cell (~5.5 km); 9,527 cells over the 8 NE states (+ Darjeeling hills).
- Labels: NASA Global Landslide Catalog 2007-2016, events with location accuracy ≤ 10 km.
- Training set: 7,065 cells (173 with landslides, base rate 2.4 %); negatives restricted to cells ≤ 10 km from a major road
  (reporting-bias control). Sikkim + Darjeeling/Kalimpong hills **held out completely**.
- Features (18): elevation mean/std, relief, slope mean, share of slopes >30°/>45°, aspect (north/east), curvature, TWI,
  land-cover fractions (tree, crop, built-up, bare/snow, grass/shrub), IMD rainfall climatology (annual, typical max 1-day/3-day).

| Model | Spatial block CV ROC-AUC (5 folds, 1°×1° blocks) | PR-AUC | Random CV ROC-AUC | Sikkim hold-out ROC-AUC |
|---|---|---|---|---|
| **XGBoost** | **0.821** (fold mean 0.781 ± 0.118) | **0.233** | 0.859 | **0.695** (131 cells, 39 positive) |
| Logistic regression | 0.780 | 0.174 | 0.801 | 0.520 |
| Slope only (no training) | 0.619 | 0.029 | 0.619 | 0.435 |

At a fixed operating point (top 20 % of cells flagged), XGBoost recalls 69 % of landslide cells with precision 8.5 %
(base rate 2.4 %, i.e. 3.5× enrichment). Plots: `susceptibility_roc_pr.png`, `susceptibility_auc_by_cv.png`,
`susceptibility_confusion.png`, `shap_summary.png`, `susceptibility_map.png`.

**Reading the numbers honestly**
- Spatial CV is lower than random CV (0.82 vs 0.86): random CV leaks information between neighbouring cells.
- Performance drops on the unseen Sikkim region (0.70) - the model transfers, but imperfectly.
- Slope alone is *below chance* in Sikkim: reported landslides cluster along valley roads, not on the steepest (often
  unpopulated) slopes. SHAP also shows built-up land cover as a strong driver. Both point to reporting bias in GLC.

## 2. Rainfall trigger (when?)

- Trigger = highest percentile of the 1/3/7/14-day rainfall total relative to the same IMD pixel's 2005-2024 history.
- On 262 non-pilot landslide days the median trigger was the **97th** percentile (IQR 91st-99.4th) vs the 84th on
  ordinary monsoon days (`trigger_calibration.png`).
- Thresholds chosen on training regions only, with an a-priori alert-fatigue limit (High on ≤ 5 % of ordinary monsoon days).

## 3. Sikkim / Darjeeling backtest 2007-2016 (out-of-sample)

| Variant | Events | Hits | POD | Alert-days per district per year | FAR (upper bound) |
|---|---|---|---|---|---|
| **Full model** (susceptibility × rain × soil moisture) | 112 | 51 | **0.46** | 18.6 | 0.94 |
| Without soil moisture | 112 | 42 | 0.38 | 12.4 | 0.93 |
| Without susceptibility | 112 | 41 | 0.37 | 11.6 | 0.93 |
| Rain-only rule (≥ 99th pct) | 112 | 45 | 0.40 | 18.1 | 0.94 |

Hit = district at High or above on the event day or the day before. Timeline: `backtest_timeline.png`.

**Interpretation**
- At about the same alert frequency (18.6 vs 18.1 alert-days per district per year) the full model detects more events
  than the rain-only rule (POD 0.46 vs 0.40). Susceptibility adds value over a constant (0.37 → 0.46).
- Soil moisture (ERA5, all 23 pilot pixels) raises POD from 0.38 to 0.46 but also raises alert-days (12.4 → 18.6):
  part of the gain is simply more alerting. The soil-moisture weight (±15 %) was fixed a priori, not tuned.
- False-alarm ratio is high, but GLC records only reported (mostly damaging) events, so many "false alarms" may be
  unrecorded slides. FAR is an upper bound, not a measured value.
- Weak points: events with 25-50 km location error, and short local cloudbursts invisible to 25 km gridded rain.
  This is a **regional screening** tool; slope-scale warning needs local rain gauges and slope instruments.

## 4. Software checks
- `.\make test` → 23 tests (risk monotonicity, percentile maths, alert de-dup/cooldown/escalation/all-clear,
  rerouting/cut-off, API roles, simulate → alert flow, offline report idempotency, sensor ingestion, live-data
  parsing and fallback, exports + simulated flag, SSE push, alert resolve, login throttle, security headers).
- Browser checks (scripts/cdp.py, headless Chrome): offline queue → reconnect → auto-sync; full app reload with network off.
