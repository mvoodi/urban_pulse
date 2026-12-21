"""Mining task 2 (regression) and task 3 (classification): next-year poverty.

Task 2: predict the poverty rate of a region in year t+1 from data of year t.
Task 3: predict whether the poverty rate of a region will RISE in year t+1.

Evaluation: walk-forward (expanding window) validation by year.
  For every test year T = 2019 ... 2024 the model is trained only on rows whose
  target year is < T and tested on the 9 regions in year T. No row from the
  future is ever used for training. Metrics are averaged over the 54 test rows.

Model selection without touching the test years:
  validation years 2016-2018 (same walk-forward scheme) are used to choose, for
  every model family, the feature set and the hyper-parameter. Only the chosen
  configuration is then evaluated on the test years 2019-2024. The table of ALL
  configurations on the test years is saved only as an ablation (not used to choose).

Baselines:
  regression     - persistence: poverty(t+1) = poverty(t)
                 - region mean: mean poverty of that region in the training years
  classification - majority class of the training set
                 - "momentum": predict a rise if poverty rose from t-1 to t

Leakage check (reports/leakage_check.csv):
  1. assertions: every feature is from year <= t, target from t+1; train and test
     target years never overlap; scaler lives inside the sklearn Pipeline
  2. demonstration of what happens WITH leakage:
       a) random shuffled K-Fold instead of time split
       b) adding same-year (t+1) features that are not known at forecast time
       c) fitting the scaler on all data before the split
"""
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.base import clone
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, f1_score, mean_absolute_error,
                             mean_squared_error, roc_auc_score)
from sklearn.model_selection import KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from config import FIG, PROCESSED, ROOT
from features import forecast_table, model_features

SEED = 42
VAL_YEARS = [2016, 2017, 2018]        # target years for model selection
TEST_YEARS = list(range(2019, 2025))  # target years used as test folds

FEATURE_SETS = {
    "core": ["poverty_rate", "poverty_change", "unemployment_rate", "log_rel_grp_pc", "income_ratio",
             "real_wage_growth", "grp_share_agri"],
    "regional": None,   # all regional features (filled in main)
    "full": None,       # regional + national World Bank context (filled in main)
}


class MeanReversion:
    """poverty(t+1) - poverty(t) = lam * (region mean - poverty(t)); lam fitted on training rows.
    A one-parameter model: survey-based poverty is noisy and tends to move back to the
    region's usual level."""

    def fit(self, tr):
        self.means = tr.groupby("region_code").poverty_rate.mean()
        gap = tr.region_code.map(self.means) - tr.poverty_rate
        d = tr.target - tr.poverty_rate
        self.lam = float(np.clip((gap * d).sum() / (gap ** 2).sum(), 0, 1))
        return self

    def predict(self, te):
        gap = te.region_code.map(self.means).fillna(te.poverty_rate) - te.poverty_rate
        return te.poverty_rate.values + self.lam * gap.values


def reg_candidates():
    """(family, config name, feature set, estimator) - models predict the CHANGE of poverty"""
    out = []
    for fs in FEATURE_SETS:
        for a in (1.0, 10.0, 100.0):
            out.append(("Ridge", f"alpha={a:g}", fs, make_pipeline(StandardScaler(), Ridge(alpha=a))))
        for leaf in (3, 6):
            out.append(("Random Forest", f"min_leaf={leaf}", fs,
                        RandomForestRegressor(n_estimators=300, min_samples_leaf=leaf, max_features=0.5,
                                              random_state=SEED, n_jobs=1)))
        out.append(("Gradient Boosting", "depth=2", fs,
                    GradientBoostingRegressor(n_estimators=150, max_depth=2, learning_rate=0.05,
                                              subsample=0.8, random_state=SEED)))
    return out


def cls_candidates():
    out = []
    for fs in FEATURE_SETS:
        for c in (0.1, 1.0):
            out.append(("Logistic Regression", f"C={c:g}", fs,
                        make_pipeline(StandardScaler(), LogisticRegression(C=c, class_weight="balanced",
                                                                           max_iter=2000))))
        out.append(("Random Forest", "min_leaf=3", fs,
                    RandomForestClassifier(n_estimators=300, min_samples_leaf=3, max_features=0.5,
                                           class_weight="balanced", random_state=SEED, n_jobs=1)))
    return out


def reg_metrics(y, p):
    return {"MAE": mean_absolute_error(y, p), "RMSE": float(np.sqrt(mean_squared_error(y, p))),
            "bias": float(np.mean(p - y))}


def folds(df, years):
    for T in years:
        tr, te = df[df.target_year < T], df[df.target_year == T]
        # ---- leakage assertions
        assert tr.target_year.max() < te.target_year.min(), "train overlaps test in time"
        assert (te.year < te.target_year).all() and (tr.year < tr.target_year).all()
        yield T, tr, te


def wf_regression(df, years, est, feats):
    pred = []
    for T, tr, te in folds(df, years):
        if isinstance(est, MeanReversion):
            pred.append(pd.Series(MeanReversion().fit(tr).predict(te), index=te.index))
        else:
            m = clone(est).fit(tr[feats], tr.target - tr.poverty_rate)
            pred.append(pd.Series(te.poverty_rate.values + m.predict(te[feats]), index=te.index))
    return pd.concat(pred)


def wf_classification(df, years, est, feats):
    prob = []
    for T, tr, te in folds(df, years):
        y_tr = (tr.target > tr.poverty_rate).astype(int)
        m = clone(est).fit(tr[feats], y_tr)
        prob.append(pd.Series(m.predict_proba(te[feats])[:, 1], index=te.index))
    return pd.concat(prob)


def select(df, years, kind):
    """choose, per model family, the configuration with the best validation score"""
    rows, best = [], {}
    cands = reg_candidates() if kind == "reg" else cls_candidates()
    vy = df[df.target_year.isin(years)]
    for fam, cfg, fs, est in cands:
        feats = FEATURE_SETS[fs]
        if kind == "reg":
            p = wf_regression(df, years, est, feats)
            score = mean_absolute_error(vy.target, p.loc[vy.index])
        else:
            p = wf_classification(df, years, est, feats)
            score = -balanced_accuracy_score((vy.target > vy.poverty_rate).astype(int), (p.loc[vy.index] >= 0.5))
        rows.append({"family": fam, "config": cfg, "feature_set": fs,
                     ("val_MAE" if kind == "reg" else "val_balanced_accuracy"): abs(score)})
        if fam not in best or score < best[fam][0]:
            best[fam] = (score, cfg, fs, est)
    return pd.DataFrame(rows), {f: v[1:] for f, v in best.items()}


def walk_forward(df, chosen_reg, chosen_cls):
    """test-period predictions of the chosen models and the baselines"""
    te_all = df[df.target_year.isin(TEST_YEARS)]
    out = te_all[["region_code", "region", "year", "target_year", "poverty_rate", "poverty_lag1",
                  "poverty_change", "target"]].copy()
    out["pred_Persistence"] = out.poverty_rate
    rm = []
    for T, tr, te in folds(df, TEST_YEARS):
        m = tr.groupby("region_code").target.mean()
        rm.append(te.region_code.map(m).fillna(tr.target.mean()))
    out["pred_Region mean"] = pd.concat(rm)
    out["pred_Mean reversion"] = wf_regression(df, TEST_YEARS, MeanReversion(), None)
    for fam, (cfg, fs, est) in chosen_reg.items():
        out[f"pred_{fam}"] = wf_regression(df, TEST_YEARS, est, FEATURE_SETS[fs])
    # classification
    maj = []
    for T, tr, te in folds(df, TEST_YEARS):
        share = (tr.target > tr.poverty_rate).mean()
        maj.append(pd.Series(share, index=te.index))
    out["prob_Majority class"] = pd.concat(maj)
    out["cls_Majority class"] = (out["prob_Majority class"] >= 0.5).astype(int)
    out["cls_Momentum"] = (out.poverty_change > 0).astype(int)
    out["prob_Momentum"] = out["cls_Momentum"].astype(float)
    for fam, (cfg, fs, est) in chosen_cls.items():
        out[f"prob_{fam}"] = wf_classification(df, TEST_YEARS, est, FEATURE_SETS[fs])
        out[f"cls_{fam}"] = (out[f"prob_{fam}"] >= 0.5).astype(int)
    return out.reset_index(drop=True)


def leakage_demo(df, feats, model):
    """show how much a careless setup would overstate accuracy (chosen Random Forest)"""
    res = []

    def wf(features, data=df):
        preds = []
        for T in TEST_YEARS:
            tr, te = data[data.target_year < T], data[data.target_year == T]
            m = clone(model).fit(tr[features], tr.target - tr.poverty_rate)
            preds.append(pd.DataFrame({"y": te.target, "p": te.poverty_rate + m.predict(te[features])}))
        p = pd.concat(preds)
        return mean_absolute_error(p.y, p.p)

    res.append({"setup": "Correct: walk-forward, features from year t only", "MAE": wf(feats)})
    # sanity: no feature may be the target itself (would give MAE ~ 0)
    assert "target" not in feats

    # a) random K-fold: future years end up in the training set
    kf = KFold(n_splits=5, shuffle=True, random_state=SEED)
    sub = df[df.target_year.isin(TEST_YEARS)]  # same test rows as walk-forward
    preds = []
    for tr_idx, te_idx in kf.split(sub):
        te = sub.iloc[te_idx]
        tr = df.drop(index=te.index)  # everything else, including future years
        m = clone(model).fit(tr[feats], tr.target - tr.poverty_rate)
        preds.append(pd.DataFrame({"y": te.target, "p": te.poverty_rate + m.predict(te[feats])}))
    p = pd.concat(preds)
    res.append({"setup": "LEAK a) random shuffled 5-fold (future years in training)",
                "MAE": mean_absolute_error(p.y, p.p)})

    # b) same-year features of the target year
    leak = [c for c in df.columns if c.startswith("LEAK_")]
    dfl = df.dropna(subset=leak)
    res.append({"setup": "LEAK b) + unemployment, income ratio, real wage growth of year t+1",
                "MAE": wf(feats + leak, dfl)})

    # c) scaler fitted on ALL rows before splitting (Ridge, where scaling matters)
    ridge = Ridge(alpha=1.0)
    Xall = pd.DataFrame(StandardScaler().fit_transform(df[feats]), columns=feats, index=df.index)
    pc, pr = [], []
    for T in TEST_YEARS:
        tr, te = df[df.target_year < T], df[df.target_year == T]
        m1 = clone(ridge).fit(Xall.loc[tr.index], tr.target - tr.poverty_rate)
        pc.append(pd.DataFrame({"y": te.target, "p": te.poverty_rate + m1.predict(Xall.loc[te.index])}))
        m2 = make_pipeline(StandardScaler(), clone(ridge)).fit(tr[feats], tr.target - tr.poverty_rate)
        pr.append(pd.DataFrame({"y": te.target, "p": te.poverty_rate + m2.predict(te[feats])}))
    pc, pr = pd.concat(pc), pd.concat(pr)
    res.append({"setup": "Ridge (alpha=1, full features), scaler inside Pipeline - correct", "MAE": mean_absolute_error(pr.y, pr.p)})
    res.append({"setup": "LEAK c) same Ridge, scaler fitted on all years before split",
                "MAE": mean_absolute_error(pc.y, pc.p)})

    # d) suspicious features: very high correlation with the target change
    delta = df.target - df.poverty_rate
    corr = df[feats].corrwith(delta).abs().sort_values(ascending=False)
    return pd.DataFrame(res), corr


def final_forecast(df, hist, best_fam, chosen_reg, wf):
    """train the best family on all known rows and forecast t+1 for the latest year"""
    latest = df[df.year == df.year.max()].copy()
    if best_fam == "Mean reversion":
        pred = MeanReversion().fit(hist).predict(latest)
    else:
        cfg, fs, est = chosen_reg[best_fam]
        feats = FEATURE_SETS[fs]
        latest = latest.dropna(subset=feats)
        pred = latest.poverty_rate.values + clone(est).fit(hist[feats], hist.target - hist.poverty_rate).predict(latest[feats])
    q80 = float(np.quantile((wf[f"pred_{best_fam}"] - wf.target).abs(), 0.8))
    latest["forecast_year"] = latest.year + 1
    latest["forecast_model"] = pred
    latest["forecast_persistence"] = latest.poverty_rate
    latest["interval80_low"] = (latest.forecast_model - q80).clip(lower=0)
    latest["interval80_high"] = latest.forecast_model + q80
    latest["model"] = best_fam
    return latest[["region_code", "region", "year", "poverty_rate", "forecast_year", "forecast_model",
                   "forecast_persistence", "interval80_low", "interval80_high", "model"]], q80


def main():
    df = forecast_table()
    all_feats = model_features(df)
    national = ["remittances_gdp", "inflation_cpi", "gdp_growth"]
    FEATURE_SETS["full"] = all_feats
    FEATURE_SETS["regional"] = [f for f in all_feats if f not in national]
    hist = df.dropna(subset=all_feats + ["target"]).copy().reset_index(drop=True)
    print(f"rows with target: {len(hist)} (years t={hist.year.min()}-{hist.year.max()}), "
          f"features: {len(all_feats)}; validation years {VAL_YEARS}, test years {TEST_YEARS}")

    # ---- model selection on validation years only
    val_reg, chosen_reg = select(hist, VAL_YEARS, "reg")
    val_cls, chosen_cls = select(hist, VAL_YEARS, "cls")
    val_reg.round(3).to_csv(ROOT / "reports" / "forecast_validation_selection.csv", index=False)
    val_cls.round(3).to_csv(ROOT / "reports" / "classification_validation_selection.csv", index=False)
    chosen = {f: {"config": c, "feature_set": fs} for f, (c, fs, _e) in chosen_reg.items()}
    print("chosen regression configs:", chosen)

    wf = walk_forward(hist, chosen_reg, chosen_cls)
    wf.to_csv(PROCESSED / "forecast_walkforward.csv", index=False)

    # ---- regression metrics (test years)
    baselines = ("Persistence", "Region mean")
    reg_models = [c[5:] for c in wf.columns if c.startswith("pred_")]
    m_rows, f_rows = [], []
    pers_err = (wf["pred_Persistence"] - wf.target).abs()
    for name in reg_models:
        r = reg_metrics(wf.target, wf[f"pred_{name}"])
        r["skill_vs_persistence_%"] = (1 - r["MAE"] / pers_err.mean()) * 100
        err = (wf[f"pred_{name}"] - wf.target).abs()
        r["years_better_than_persistence"] = int(sum(err[wf.target_year == T].mean() < pers_err[wf.target_year == T].mean()
                                                     for T in TEST_YEARS))
        # paired bootstrap of the MAE difference vs persistence (95% CI)
        rng = np.random.default_rng(SEED)
        diff = (err - pers_err).values
        boots = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(2000)]
        r["MAE_diff_vs_persistence_CI95"] = f"[{np.percentile(boots, 2.5):.2f}, {np.percentile(boots, 97.5):.2f}]"
        cfg = chosen.get(name, {})
        m_rows.append({"model": name, "type": "baseline" if name in baselines else "model",
                       "config": f"{cfg.get('config', '')} {cfg.get('feature_set', '')}".strip(), **r})
        for T in TEST_YEARS:
            s_ = wf[wf.target_year == T]
            f_rows.append({"model": name, "test_year": T, **reg_metrics(s_.target, s_[f"pred_{name}"])})
    reg_res = pd.DataFrame(m_rows).sort_values("MAE")
    folds_df = pd.DataFrame(f_rows)
    reg_res.round(3).to_csv(ROOT / "reports" / "forecast_metrics.csv", index=False)
    folds_df.round(3).to_csv(ROOT / "reports" / "forecast_metrics_by_year.csv", index=False)

    # ablation: every candidate on the test years (NOT used for selection)
    abl = []
    te_rows = hist[hist.target_year.isin(TEST_YEARS)]
    for fam, cfg, fs, est in reg_candidates():
        pr = wf_regression(hist, TEST_YEARS, est, FEATURE_SETS[fs])
        abl.append({"family": fam, "config": cfg, "feature_set": fs,
                    "test_MAE": mean_absolute_error(te_rows.target, pr.loc[te_rows.index])})
    pd.DataFrame(abl).sort_values("test_MAE").round(3).to_csv(
        ROOT / "reports" / "forecast_ablation_all_configs_test.csv", index=False)

    # ---- classification metrics (test years)
    y = (wf.target > wf.poverty_rate).astype(int)
    c_rows = []
    for name in [c[4:] for c in wf.columns if c.startswith("cls_")]:
        prob = wf[f"prob_{name}"]
        auc = roc_auc_score(y, prob) if prob.nunique() > 1 else 0.5
        c_rows.append({"model": name, "type": "baseline" if name in ("Majority class", "Momentum") else "model",
                       "accuracy": accuracy_score(y, wf[f"cls_{name}"]),
                       "balanced_accuracy": balanced_accuracy_score(y, wf[f"cls_{name}"]),
                       "F1 (rise)": f1_score(y, wf[f"cls_{name}"], zero_division=0), "ROC_AUC": auc})
    cls_res = pd.DataFrame(c_rows).sort_values("balanced_accuracy", ascending=False)
    cls_res.round(3).to_csv(ROOT / "reports" / "classification_metrics.csv", index=False)

    # ---- leakage
    rf_cfg, rf_fs, rf_est = chosen_reg["Random Forest"]
    leak, corr = leakage_demo(hist, FEATURE_SETS[rf_fs], rf_est)
    leak.round(3).to_csv(ROOT / "reports" / "leakage_check.csv", index=False)
    corr.round(3).to_csv(ROOT / "reports" / "leakage_feature_target_corr.csv")

    # ---- final forecast with the best model on the TEST years (baselines excluded)
    best = reg_res[reg_res.type == "model"].iloc[0]["model"]
    fc, q80 = final_forecast(df, hist, best, chosen_reg, wf)
    fc.round(2).to_csv(PROCESSED / "forecast_2025.csv", index=False)

    # importance (Random Forest permutation importance + standardised Ridge coefficients, full features)
    d = hist.target - hist.poverty_rate
    rf = RandomForestRegressor(n_estimators=300, min_samples_leaf=3, max_features=0.5, random_state=SEED,
                               n_jobs=1).fit(hist[all_feats], d)
    pi = permutation_importance(rf, hist[all_feats], d, n_repeats=30, random_state=SEED,
                                scoring="neg_mean_absolute_error")
    ridge_full = make_pipeline(StandardScaler(), Ridge(alpha=10.0)).fit(hist[all_feats], d)
    imp = pd.DataFrame({"feature": all_feats, "rf_permutation_importance": pi.importances_mean,
                        "ridge_coef_std": ridge_full[-1].coef_}).sort_values("rf_permutation_importance",
                                                                              ascending=False)
    imp.round(4).to_csv(ROOT / "reports" / "forecast_feature_importance.csv", index=False)

    # ---- figures
    fig, ax = plt.subplots(figsize=(10, 5))
    piv = folds_df.pivot(index="test_year", columns="model", values="MAE")
    for col in piv.columns:
        ls = "--" if col in baselines else "-"
        ax.plot(piv.index, piv[col], ls, marker="o", label=col)
    ax.set(title="Walk-forward MAE by test year (lower = better)", xlabel="target year", ylabel="MAE, p.p.")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(FIG / "fc_01_mae_by_year.png", dpi=140); plt.close(fig)

    fig, axes = plt.subplots(3, 3, figsize=(14, 10), sharex=True)
    for ax, (code, s_) in zip(axes.ravel(), wf.groupby("region_code")):
        ax.plot(s_.target_year, s_.target, "k-o", label="actual")
        ax.plot(s_.target_year, s_["pred_Persistence"], "--", color="grey", label="persistence")
        ax.plot(s_.target_year, s_[f"pred_{best}"], "-s", color="tab:red", label=best)
        ax.set_title(s_.region.iloc[0], fontsize=10)
    axes[0, 0].legend(fontsize=7)
    fig.suptitle("Walk-forward forecasts of next-year poverty rate, %", y=1.0)
    fig.tight_layout(); fig.savefig(FIG / "fc_02_forecasts_by_region.png", dpi=140); plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 6))
    top = imp.head(12).iloc[::-1]
    ax.barh(top.feature, top.rf_permutation_importance, color="tab:blue")
    ax.set(title="Permutation importance (Random Forest, all features, in-sample)", xlabel="MAE increase when shuffled")
    fig.tight_layout(); fig.savefig(FIG / "fc_03_importance.png", dpi=140); plt.close(fig)

    fig, ax = plt.subplots(figsize=(11, 4.5))
    sns.barplot(data=leak, y="setup", x="MAE", ax=ax, color="tab:orange")
    ax.set(title="Leakage check: MAE of correct setups vs. leaky setups (test years 2019-2024)", ylabel="")
    for i, v in enumerate(leak.MAE):
        ax.text(v + 0.05, i, f"{v:.2f}", va="center")
    fig.tight_layout(); fig.savefig(FIG / "fc_04_leakage.png", dpi=140); plt.close(fig)

    summary = {"n_rows": int(len(hist)), "features_all": all_feats, "feature_sets": FEATURE_SETS,
               "validation_years": VAL_YEARS, "test_years": TEST_YEARS, "chosen_regression": chosen,
               "chosen_classification": {f: {"config": c, "feature_set": fs} for f, (c, fs, _e) in chosen_cls.items()},
               "best_model": best,
               "regression": reg_res.round(3).to_dict(orient="records"),
               "classification": cls_res.round(3).to_dict(orient="records"),
               "leakage": leak.round(3).to_dict(orient="records"),
               "interval80_halfwidth": round(q80, 2),
               "class_balance_rise_share": round(float(y.mean()), 3)}
    (ROOT / "reports" / "forecast_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(reg_res.round(3).to_string(index=False))
    print(folds_df.pivot(index="test_year", columns="model", values="MAE").round(2).to_string())
    print(cls_res.round(3).to_string(index=False), f"\nshare of 'rise' in test: {y.mean():.2f}")
    print(leak.round(3).to_string(index=False))
    print("top |corr| with target change:\n", corr.head(5).round(3).to_string())
    print(imp.head(8).round(3).to_string(index=False))
    print(fc.round(1).to_string(index=False))
    print(pd.DataFrame(abl).sort_values("test_MAE").head(8).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
