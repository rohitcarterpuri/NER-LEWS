# PPT outline (10-12 slides, ~7 minutes + live demo)

1. **Title** - NER Landslide Early Warning System · PS 26001 (MDoNER) · team names.
2. **Problem** - monsoon landslides in NER: lives, roads (NH10 lifeline of Sikkim), isolation. One photo + 2 verified stats.
3. **What we built** - 6 capabilities as icons: susceptibility map · rain-triggered risk · multilingual alerts · road
   rerouting · village priority · offline field reports. "Runs fully offline, open data only, one command."
4. **Data** - 6 open sources with logos/names; resolution; "no API keys". Note simulated feed + labelling.
5. **How risk is computed** - the risk-flow diagram from `docs/architecture.md` (susceptibility × rain percentile × soil).
6. **Model + honest validation** - `susceptibility_auc_by_cv.png`: XGBoost 0.82 spatial CV vs 0.78 LR vs 0.62 slope;
   random CV 0.86 is optimistic; Sikkim hold-out 0.70.
7. **Explainability** - SHAP summary + one cell card screenshot.
8. **Backtest** - `backtest_timeline.png` + table: POD 0.46 at ~19 alert-days/district/yr vs rain-only 0.40 at 18;
   FAR upper bound. Say what it is *not* (slope-scale warning).
9. **Architecture** - system diagram; FastAPI + SQLite + React PWA + MapLibre + APScheduler + XGBoost.
10. **Live demo** - switch to the browser (script in `docs/demo-script.md`).
11. **Limitations & next steps** - top 5 from DECISIONS.md; sensors via ingestion API, IMERG/IMD real-time, 30 m slope units, native-reviewed translations.
12. **Thank you / Q&A** - backup slide with the decisions table.
