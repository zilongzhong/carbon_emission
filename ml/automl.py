"""Predict ag_c_combusted from Landsat bands, dNBR and fire weather (Step 5).

Reads ml.features, compares FLAML-tuned models with a mean baseline on
held-out fires, prints the results and writes them to ml.* for Power BI.

    python ml\\automl.py --budget 60     # quick test
    python ml\\automl.py                 # full search, 180 s

Evaluation
  Outer loop: GroupKFold over fires (all plots of a fire are held out together).
  Inner loop: FLAML tunes each model on the training fires only, with its own
  group-wise CV, so the held-out fires never influence tuning.
  Baseline:  predicts the training-fold mean.
  Metrics:   RMSE and MAE, pooled over all held-out predictions and per fold.
  Importance: permutation importance on the held-out fold (increase in RMSE).

Connection: libpq environment (PGHOST, PGDATABASE, PGUSER; password from pgpass).
"""
import argparse
import json
import logging
import os
import warnings
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import psycopg
from flaml import AutoML
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import GroupKFold

FEATURES = ["sr_b2", "sr_b3", "sr_b4", "sr_b5", "sr_b6", "sr_b7", "dnbr",
            "drought_code", "wind_speed", "ffmc", "temperature"]
TARGET = "target_ag_c_combusted"
MODELS = {  # label -> FLAML estimator name
    "LightGBM (gradient boosting)": "lgbm",
    "Random forest": "rf",
    "Extra trees": "extra_tree",
    "XGBoost": "xgboost",
}
BASELINE = "Baseline (mean)"


def connect():
    return psycopg.connect(host=os.environ.get("PGHOST", "localhost"),
                           dbname=os.environ.get("PGDATABASE", "firecarbon"))


def rmse(y, p):
    return float(np.sqrt(mean_squared_error(y, p)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--budget", type=int, default=180, help="total search time in seconds (default 180)")
    ap.add_argument("--folds", type=int, default=5, help="outer folds over fires (default 5)")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    logging.getLogger("flaml").setLevel(logging.ERROR)
    warnings.filterwarnings("ignore")

    with connect() as con:
        df = pd.read_sql_query(  # noqa: pandas warns for non-SQLAlchemy connections
            f"select plot_key, fire_id, {', '.join(FEATURES)}, {TARGET} from ml.features order by plot_key",
            con)
    X, y, groups = df[FEATURES].astype(float), df[TARGET].astype(float).to_numpy(), df["fire_id"].to_numpy()
    n_fires = len(np.unique(groups))
    per_fit = max(1.0, args.budget / (len(MODELS) * args.folds))
    print(f"{len(df)} plots, {n_fires} fires, {len(FEATURES)} predictors; "
          f"{args.folds} outer folds over fires; {per_fit:.1f} s search per model and fold\n")

    outer = GroupKFold(n_splits=args.folds, shuffle=True, random_state=args.seed)
    preds = {m: np.full(len(df), np.nan) for m in [BASELINE, *MODELS]}
    fold_of = np.zeros(len(df), dtype=int)
    fold_rows, importances, configs = [], {m: [] for m in MODELS}, {m: [] for m in MODELS}

    for k, (tr, te) in enumerate(outer.split(X, y, groups), start=1):
        fold_of[te] = k
        med = X.iloc[tr].median()                      # impute from the training fires only
        Xtr, Xte = X.iloc[tr].fillna(med), X.iloc[te].fillna(med)
        test_fires = ", ".join(sorted(np.unique(groups[te])))

        preds[BASELINE][te] = y[tr].mean()
        for label, est in MODELS.items():
            automl = AutoML()
            automl.fit(Xtr, y[tr], task="regression", metric="rmse", estimator_list=[est],
                       time_budget=per_fit, eval_method="cv", n_splits=3, split_type="group",
                       groups=groups[tr], seed=args.seed, verbose=0)
            preds[label][te] = automl.predict(Xte)
            configs[label].append(automl.best_config)
            pi = permutation_importance(automl.model.estimator, Xte, y[te], n_repeats=10,
                                        random_state=args.seed, scoring="neg_root_mean_squared_error")
            importances[label].append(pi.importances_mean)
        for label in preds:
            fold_rows.append((label, k, test_fires, len(te), rmse(y[te], preds[label][te]),
                              float(mean_absolute_error(y[te], preds[label][te]))))
        print(f"fold {k}: {len(te):3d} plots from {test_fires}")

    # ---------------------------------------------------------- summary --
    folds = pd.DataFrame(fold_rows, columns=["model", "fold", "test_fires", "n_test", "rmse", "mae"])
    base_fold_rmse = folds[folds.model == BASELINE].set_index("fold").rmse
    rows = []
    for label, p in preds.items():
        wins = (folds[folds.model == label].set_index("fold").rmse < base_fold_rmse).sum()
        rows.append({"model": label, "is_baseline": label == BASELINE,
                     "rmse": rmse(y, p), "mae": float(mean_absolute_error(y, p)),
                     "fold_wins": int(wins)})
    res = pd.DataFrame(rows)
    base_rmse = res.loc[res.is_baseline, "rmse"].item()
    # "Clearly beats": pooled RMSE at least 5% below the baseline AND better in most folds.
    # (5% is a judgement call: smaller gains are within run-to-run noise of a 3-minute search.)
    res["beats_baseline"] = ((~res.is_baseline) & (res.rmse <= 0.95 * base_rmse)
                             & (res.fold_wins > args.folds / 2))
    res = res.sort_values("rmse")

    print("\nHeld-out fires, ag_c_combusted (g C m-2):")
    print(res.assign(rmse=res.rmse.round(1), mae=res.mae.round(1),
                     fold_wins=res.fold_wins.astype(str) + f"/{args.folds}")
          [["model", "rmse", "mae", "fold_wins", "beats_baseline"]].to_string(index=False))
    best = res[~res.is_baseline].iloc[0]
    if res.beats_baseline.any():
        base_mae = res.loc[res.is_baseline, "mae"].item()
        print(f"\nBest: {best.model}, RMSE {best.rmse:.1f} vs baseline {base_rmse:.1f}, "
              f"MAE {best.mae:.1f} vs {base_mae:.1f}.")
    else:
        print(f"\nNo model clearly beats the mean baseline (best: {best.model}, RMSE {best.rmse:.1f} "
              f"vs {base_rmse:.1f}). Report that: it is a real result.")

    imp = pd.DataFrame({m: np.mean(v, axis=0) for m, v in importances.items()}, index=FEATURES)
    print(f"\nPermutation importance for {best.model} (increase in RMSE when shuffled):")
    print(imp[best.model].sort_values(ascending=False).round(1).to_string())

    # ------------------------------------------------------------ save --
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with connect() as con, con.cursor() as cur:
        cur.execute("insert into ml.runs (run_id, budget_s, n_plots, n_fires, n_folds, features) "
                    "values (%s, %s, %s, %s, %s, %s)",
                    (run_id, args.budget, len(df), n_fires, args.folds, ", ".join(FEATURES)))
        cur.executemany(
            "insert into ml.model_results (run_id, model, is_baseline, rmse, mae, beats_baseline, best_config) "
            "values (%s, %s, %s, %s, %s, %s, %s)",
            [(run_id, r.model, bool(r.is_baseline), r.rmse, r.mae, bool(r.beats_baseline),
              None if r.is_baseline else json.dumps(configs[r.model], default=str)[:4000])
             for r in res.itertuples()])
        cur.executemany(
            "insert into ml.predictions (run_id, model, plot_key, fire_id, fold, actual, predicted) "
            "values (%s, %s, %s, %s, %s, %s, %s)",
            [(run_id, m, df.plot_key[i], groups[i], int(fold_of[i]), float(y[i]), float(p[i]))
             for m, p in preds.items() for i in range(len(df))])
        cur.executemany("insert into ml.fold_results (run_id, model, fold, test_fires, n_test, rmse, mae) "
                        "values (%s, %s, %s, %s, %s, %s, %s)",
                        [(run_id, *r) for r in folds.itertuples(index=False)])
        cur.executemany("insert into ml.feature_importance (run_id, model, feature, importance) "
                        "values (%s, %s, %s, %s)",
                        [(run_id, m, f, float(imp.at[f, m])) for m in imp.columns for f in FEATURES])
    print(f"\nSaved run {run_id} to ml.runs, ml.model_results, ml.predictions, "
          f"ml.fold_results, ml.feature_importance.")


if __name__ == "__main__":
    main()
