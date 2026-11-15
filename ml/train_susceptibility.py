"""Landslide susceptibility model (XGBoost) with spatial block cross-validation and baselines.

Design (see DECISIONS.md):
  * Unit: 0.05 deg cell. Positive = >=1 NASA GLC event with location accuracy <= 10 km in the cell.
  * Negatives: event-free cells within 10 km of a major OSM road and not adjacent to a positive cell
    (reduces reporting bias: landslides there would likely have been reported).
  * Sikkim + Darjeeling hills are HELD OUT entirely (pilot / backtest region).
  * Spatial CV: GroupKFold(5) on 1x1 deg blocks. Also random 5-fold CV to show the optimism gap.
  * Baselines: logistic regression (same features), slope-only ranking (no training).
  * Operating points fixed a priori: flag the top 20 % / top 10 % of cells (no threshold tuning on test folds).
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import roc_auc_score, average_precision_score, roc_curve, precision_recall_curve, confusion_matrix
from xgboost import XGBClassifier
import shap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
from plotstyle import plt, SERIES, INK2, MUTED, SEQ, STATUS  # noqa: E402

PROC = ROOT / "data" / "processed"; RES = ROOT / "docs" / "results"; RES.mkdir(parents=True, exist_ok=True)
FEATURES = ["elev_mean", "elev_std", "relief", "slope_mean", "frac_slope30", "frac_slope45", "northness", "eastness",
            "curvature", "twi_mean", "lc_tree", "lc_crop", "lc_built", "lc_bare", "lc_grass_shrub",
            "rain_annual_mm", "rain_max1d_mm", "rain_max3d_mm"]
PILOT = ["Sikkim", "West Bengal (Darjeeling hills)"]
SEED = 42


def road_distance_km(df):
    roads = gpd.read_file(PROC / "osm" / "roads_major.gpkg").to_crs(32646)
    pts = gpd.GeoDataFrame(df[["cell_id"]], geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326).to_crs(32646)
    j = gpd.sjoin_nearest(pts, roads[["geometry"]], distance_col="d").drop_duplicates("cell_id")
    return (j.set_index("cell_id").d / 1000).reindex(df.cell_id).values


def xgb(pos_weight):
    return XGBClassifier(n_estimators=400, max_depth=4, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8,
                         min_child_weight=3, reg_lambda=1.0, scale_pos_weight=pos_weight, eval_metric="aucpr",
                         random_state=SEED, n_jobs=-1)


def lr():
    return make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=5000, C=0.5))


def at_top(y, s, frac):
    thr = np.quantile(s, 1 - frac)
    p = (s >= thr).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
    return {"flag_fraction": frac, "precision": tp / max(tp + fp, 1), "recall": tp / max(tp + fn, 1),
            "tp": int(tp), "fp": int(fp), "fn": int(fn), "tn": int(tn)}


def cv_eval(X, y, groups, splitter, name):
    oof = {"xgb": np.zeros(len(y)), "lr": np.zeros(len(y)), "slope": X.slope_mean.values.astype(float)}
    folds = []
    split = splitter.split(X, y, groups) if groups is not None else splitter.split(X, y)
    for k, (tr, te) in enumerate(split):
        pw = (y[tr] == 0).sum() / max((y[tr] == 1).sum(), 1)
        m = xgb(pw).fit(X.iloc[tr], y[tr]); oof["xgb"][te] = m.predict_proba(X.iloc[te])[:, 1]
        l = lr().fit(X.iloc[tr], y[tr]); oof["lr"][te] = l.predict_proba(X.iloc[te])[:, 1]
        if y[te].sum() > 0 and (y[te] == 0).sum() > 0:
            folds.append({"fold": k, "n": int(len(te)), "pos": int(y[te].sum()),
                          **{f"auc_{m_}": roc_auc_score(y[te], oof[m_][te]) for m_ in oof}})
    res = {}
    for m_, s in oof.items():
        res[m_] = {"roc_auc": roc_auc_score(y, s), "pr_auc": average_precision_score(y, s),
                   "fold_auc_mean": float(np.mean([f[f"auc_{m_}"] for f in folds])),
                   "fold_auc_std": float(np.std([f[f"auc_{m_}"] for f in folds])),
                   "top20": at_top(y, s, 0.2), "top10": at_top(y, s, 0.1)}
    print(f"{name}: " + ", ".join(f"{m_} AUC={r['roc_auc']:.3f} PR-AUC={r['pr_auc']:.3f}" for m_, r in res.items()))
    return res, oof, folds


def main():
    ner = pd.read_parquet(PROC / "grid_ner.parquet")
    sk = pd.read_parquet(PROC / "grid_sikkim.parquet")
    ner["road_km"] = road_distance_km(ner)
    pos_xy = ner.loc[ner.label == 1, ["lon", "lat"]].values
    from scipy.spatial import cKDTree
    near_pos = cKDTree(pos_xy).query(ner[["lon", "lat"]].values)[0] < 0.075   # adjacent to a positive cell
    ner["train_eligible"] = (ner.label == 1) | ((ner.label == 0) & (ner.road_km <= 10) & ~near_pos)
    pilot = ner.state.isin(PILOT)
    train = ner[ner.train_eligible & ~pilot].reset_index(drop=True)
    test_pilot = ner[ner.train_eligible & pilot].reset_index(drop=True)
    X, y = train[FEATURES], train.label.values
    groups = (np.floor(train.lon).astype(int) * 100 + np.floor(train.lat).astype(int)).values
    print(f"train cells {len(train)} (pos {y.sum()}), spatial blocks {len(set(groups))}; pilot hold-out {len(test_pilot)} (pos {test_pilot.label.sum()})")

    spatial, oof, folds = cv_eval(X, y, groups, GroupKFold(n_splits=5), "spatial-block CV")
    random_, _, _ = cv_eval(X, y, None, StratifiedKFold(5, shuffle=True, random_state=SEED), "random CV (optimistic)")

    # final model on all non-pilot training cells
    pw = (y == 0).sum() / y.sum()
    final = xgb(pw).fit(X, y)
    final_lr = lr().fit(X, y)
    pilot_res = {}
    if test_pilot.label.sum() > 0:
        yp = test_pilot.label.values
        for m_, s in (("xgb", final.predict_proba(test_pilot[FEATURES])[:, 1]),
                      ("lr", final_lr.predict_proba(test_pilot[FEATURES])[:, 1]),
                      ("slope", test_pilot.slope_mean.values)):
            pilot_res[m_] = {"roc_auc": roc_auc_score(yp, s), "pr_auc": average_precision_score(yp, s),
                             "n": int(len(yp)), "pos": int(yp.sum()), "top20": at_top(yp, s, 0.2)}
        print("pilot hold-out:", {k: round(v["roc_auc"], 3) for k, v in pilot_res.items()})

    # predictions for every cell (NER + Sikkim grid), rank vs NER distribution
    pn = final.predict_proba(ner[FEATURES])[:, 1]; ps = final.predict_proba(sk[FEATURES])[:, 1]
    ref = np.sort(pn)
    rank = lambda p: np.searchsorted(ref, p, side="right") / len(ref)
    cls = lambda r: np.select([r >= 0.9, r >= 0.7, r >= 0.4], ["Very High", "High", "Moderate"], "Low")

    # SHAP
    expl = shap.TreeExplainer(final)
    allX = pd.concat([ner[FEATURES], sk[FEATURES]], ignore_index=True)
    sv = expl.shap_values(allX)
    ids = list(ner.cell_id) + list(sk.cell_id)
    tops = []
    for i in range(len(allX)):
        o = np.argsort(-np.abs(sv[i]))[:5]
        tops.append(json.dumps([{"feature": FEATURES[j], "value": round(float(allX.iat[i, j]), 3),
                                 "shap": round(float(sv[i, j]), 3)} for j in o]))
    out = pd.DataFrame({"cell_id": ids, "sus_prob": np.r_[pn, ps]})
    out["sus_rank"] = rank(out.sus_prob.values); out["sus_class"] = cls(out.sus_rank.values); out["shap_top"] = tops
    out.to_parquet(PROC / "susceptibility.parquet")
    final.save_model(PROC / "xgb_susceptibility.json")

    metrics = {"n_train": int(len(train)), "n_pos": int(y.sum()), "n_blocks": int(len(set(groups))),
               "features": FEATURES, "spatial_cv": spatial, "random_cv": random_, "spatial_folds": folds,
               "pilot_holdout": pilot_res, "base_rate": float(y.mean()),
               "notes": ["Labels from NASA GLC 2007-2016 (accuracy <= 10 km); strong reporting bias toward roads/towns.",
                         "Negatives restricted to cells within 10 km of major roads, not adjacent to positives.",
                         "Operating points (top 20 %/10 % of cells flagged) fixed a priori; no tuning on test folds.",
                         "Pilot (Sikkim + Darjeeling hills) never used in training or CV."]}
    (PROC / "model_metrics.json").write_text(json.dumps(metrics, indent=2, default=float))
    plots(y, oof, spatial, random_, pilot_res, sv, allX, ner, pn, rank)
    write_md(metrics)


def plots(y, oof, spatial, random_, pilot_res, sv, allX, ner, pn, rank):
    names = {"xgb": "XGBoost", "lr": "Logistic regression", "slope": "Slope only (no training)"}
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.4))
    for c, m_ in zip(SERIES, ("xgb", "lr", "slope")):
        f, t, _ = roc_curve(y, oof[m_]); ax[0].plot(f, t, color=c, label=f"{names[m_]}  AUC {spatial[m_]['roc_auc']:.3f}")
        p, r, _ = precision_recall_curve(y, oof[m_]); ax[1].plot(r, p, color=c, label=f"{names[m_]}  AP {spatial[m_]['pr_auc']:.3f}")
    ax[0].plot([0, 1], [0, 1], color=MUTED, lw=1, ls="--"); ax[1].axhline(y.mean(), color=MUTED, lw=1, ls="--", label=f"base rate {y.mean():.3f}")
    ax[0].set(title="ROC - spatial block CV (out-of-fold)", xlabel="False positive rate", ylabel="True positive rate")
    ax[1].set(title="Precision-recall - spatial block CV", xlabel="Recall", ylabel="Precision")
    for a in ax: a.legend(loc="lower right" if a is ax[0] else "upper right", fontsize=8.5)
    fig.savefig(RES / "susceptibility_roc_pr.png"); plt.close(fig)

    # confusion matrix at top-20 % operating point (XGB, OOF)
    t = spatial["xgb"]["top20"]
    cm = np.array([[t["tn"], t["fp"]], [t["fn"], t["tp"]]])
    fig, ax = plt.subplots(figsize=(4.2, 3.8))
    ax.imshow(cm, cmap=SEQ); ax.grid(False)
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{cm[i, j]}", ha="center", va="center", color="#ffffff" if cm[i, j] > cm.max() / 2 else "#0b0b0b", fontsize=13)
    ax.set_xticks([0, 1], ["not flagged", "flagged (top 20%)"]); ax.set_yticks([0, 1], ["no event", "event"])
    ax.set_title("XGBoost, spatial CV, top-20% cells flagged"); fig.savefig(RES / "susceptibility_confusion.png"); plt.close(fig)

    # AUC comparison spatial vs random CV (+ pilot)
    fig, ax = plt.subplots(figsize=(7, 3.6)); w = 0.26; xs = np.arange(3)
    for k, (lab, d) in enumerate((("Random CV", random_), ("Spatial block CV", spatial), ("Sikkim hold-out", pilot_res))):
        if not d: continue
        vals = [d[m_]["roc_auc"] for m_ in ("xgb", "lr", "slope")]
        b = ax.bar(xs + (k - 1) * w, vals, w - 0.03, color=SERIES[k], label=lab)
        ax.bar_label(b, fmt="%.2f", fontsize=8, color=INK2)
    ax.set_xticks(xs, [names[m_] for m_ in ("xgb", "lr", "slope")]); ax.set_ylim(0.4, 1); ax.set_ylabel("ROC-AUC")
    ax.axhline(0.5, color=MUTED, lw=1, ls="--"); ax.legend(fontsize=8.5, ncol=3, loc="upper right")
    ax.set_title("Validation strategy matters: random CV is optimistic"); fig.savefig(RES / "susceptibility_auc_by_cv.png"); plt.close(fig)

    shap.summary_plot(sv, allX, show=False, max_display=14, plot_size=(8, 5.5))
    plt.title("SHAP: feature contributions to susceptibility (all cells)"); plt.savefig(RES / "shap_summary.png"); plt.close("all")

    fig, ax = plt.subplots(figsize=(8, 6.5))
    sc = ax.scatter(ner.lon, ner.lat, c=rank(pn), cmap=SEQ, s=2.2, marker="s", linewidths=0)
    ev = ner[ner.label == 1]; ax.scatter(ev.lon, ev.lat, s=7, facecolors="none", edgecolors="#d03b3b", linewidths=0.7, label="cell with GLC landslide")
    ax.set_aspect(1 / np.cos(np.radians(26))); ax.grid(False)
    plt.colorbar(sc, ax=ax, shrink=0.7, label="susceptibility rank (0-1)")
    ax.legend(loc="lower right", fontsize=8.5); ax.set_title("Landslide susceptibility, NER (0.05 deg cells)")
    fig.savefig(RES / "susceptibility_map.png"); plt.close(fig)


def write_md(m):
    s, r, p = m["spatial_cv"], m["random_cv"], m["pilot_holdout"]
    L = ["# Susceptibility model - results (auto-generated by ml/train_susceptibility.py)", "",
         f"Training cells: {m['n_train']} ({m['n_pos']} positive, base rate {m['base_rate']:.3f}); spatial blocks: {m['n_blocks']} (1x1 deg).", "",
         "| Model | Spatial-CV ROC-AUC | fold mean +/- sd | Spatial-CV PR-AUC | Random-CV ROC-AUC | Sikkim hold-out ROC-AUC |",
         "|---|---|---|---|---|---|"]
    for k, n in (("xgb", "XGBoost"), ("lr", "Logistic regression"), ("slope", "Slope only")):
        L.append(f"| {n} | {s[k]['roc_auc']:.3f} | {s[k]['fold_auc_mean']:.3f} +/- {s[k]['fold_auc_std']:.3f} | {s[k]['pr_auc']:.3f} | "
                 f"{r[k]['roc_auc']:.3f} | {p[k]['roc_auc']:.3f} (n={p[k]['n']}, pos={p[k]['pos']}) |" if p else "")
    L += ["", "Operating point: flag top 20 % of cells (fixed a priori, out-of-fold predictions):", "",
          "| Model | Precision | Recall | TP | FP | FN | TN |", "|---|---|---|---|---|---|---|"]
    for k, n in (("xgb", "XGBoost"), ("lr", "Logistic regression"), ("slope", "Slope only")):
        t = s[k]["top20"]
        L.append(f"| {n} | {t['precision']:.3f} | {t['recall']:.3f} | {t['tp']} | {t['fp']} | {t['fn']} | {t['tn']} |")
    L += ["", "Notes:"] + [f"- {n}" for n in m["notes"]]
    (RES / "susceptibility_metrics.md").write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
