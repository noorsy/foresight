"""Train and honestly test a yes/no prediction model with AutoGluon.

  uv run python tools/train.py --data history.csv --target paid --date snapshot_date \\
      --id account_id --drop name,phone,age --baseline dpd:asc --value amount_paid --out models/v1

Oldest 80% of rows teach the model; the newest 20% are the exam. Then a final model is fitted on
everything and saved in <out>/final for scoring. Use --compare-to <older model dir> to check a new
model against the one in use, on the same exam rows.
"""
import argparse
import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

warnings.filterwarnings("ignore")
BANDS, SHARES = ["High", "Medium", "Low", "Very low"], [0.15, 0.30, 0.40, 0.15]
YES = {"1", "true", "yes", "y", "paid", "won", "converted", "churned"}


def to01(s: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(s) or pd.api.types.is_bool_dtype(s):
        return (s.astype(float) > 0).astype(int)
    return s.astype(str).str.strip().str.lower().isin(YES).astype(int)


def capture(y, order, share=0.2):
    y = np.asarray(y, float)
    top = np.argsort(-np.asarray(order, float), kind="stable")[: max(1, round(len(y) * share))]
    return float(y[top].sum() / y.sum()) if y.sum() > 0 else None


def solo_auc(col: pd.Series, y: pd.Series) -> float:
    ok = col.notna()
    if ok.sum() < 200 or y[ok].nunique() < 2:
        return 0.5
    x = col[ok].astype(float) if pd.api.types.is_numeric_dtype(col) or pd.api.types.is_bool_dtype(col) \
        else col[ok].astype(str).map(y[ok].groupby(col[ok].astype(str)).mean())
    a = roc_auc_score(y[ok], x)
    return max(a, 1 - a)


def models_available():
    hp = {"CAT": {}, "RF": [{"criterion": "gini"}], "XT": [{"criterion": "gini"}]}
    for key, mod in (("GBM", "lightgbm"), ("XGB", "xgboost")):
        try:
            __import__(mod)
            hp[key] = {}
        except Exception:
            pass
    return hp


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True); ap.add_argument("--target", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--id"); ap.add_argument("--date")
    ap.add_argument("--drop", default="", help="comma-separated columns the model must not use")
    ap.add_argument("--keep", default="", help="columns to keep even if they look recorded after the outcome")
    ap.add_argument("--baseline", help="how rows are ordered today, e.g. dpd:asc or score:desc")
    ap.add_argument("--value", help="column with the amount a 'yes' brought (reported, never used as input)")
    ap.add_argument("--compare-to", help="folder of the model in use")
    ap.add_argument("--time-limit", type=int, default=120)
    a = ap.parse_args()
    from autogluon.tabular import TabularPredictor

    src = Path(a.data)
    if src.is_dir():   # a folder of files: stack them; when an id appears twice the newest file wins
        files = sorted(src.glob("*.csv"), key=lambda f: (f.stat().st_mtime, f.name))
        if not files:
            raise SystemExit(f"No CSV files in {src}")
        df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
        if a.id and a.id in df.columns:
            df = df.drop_duplicates(a.id, keep="last")
    else:
        df = pd.read_csv(src)
    if a.target not in df.columns:
        raise SystemExit(f"The outcome column '{a.target}' is not in the data. Columns: {', '.join(map(str, df.columns))}")
    df = df[df[a.target].notna()].copy()
    df[a.target] = to01(df[a.target])
    n_yes = int(df[a.target].sum())
    if len(df) < 500 or n_yes < 50 or len(df) - n_yes < 50:
        raise SystemExit(f"Not enough history to train: {len(df)} rows with a known outcome ({n_yes} yes, {len(df) - n_yes} no). "
                         "Need at least 500 rows with 50 of each.")
    split = "newest 20% by " + a.date if a.date else "random 20% (no date column given)"
    df = df.sort_values(a.date).reset_index(drop=True) if a.date else df.sample(frac=1, random_state=7).reset_index(drop=True)
    # Excluded columns must really be excluded: match names ignoring case and spaces, and stop if one is not found.
    by_norm = {}
    for c in df.columns:   # "Age" and "age " are the same name here: excluding one excludes both
        by_norm.setdefault(str(c).strip().casefold(), []).append(c)
    asked = [c.strip() for c in a.drop.split(",") if c.strip()]
    unmatched = [c for c in asked if c.casefold() not in by_norm]
    if unmatched:
        raise SystemExit(f"Columns to exclude were not found in the data: {', '.join(unmatched)}. "
                         f"Columns in the data: {', '.join(map(str, df.columns))}")
    dropped = {col: "you excluded it" for c in asked for col in by_norm[c.casefold()]}
    for c in (a.id, a.date, a.value):
        if c and c in df.columns:
            dropped.setdefault(c, "id, date or result column")
    keep = set(a.keep.split(","))
    for c in df.columns:
        if c == a.target or c in dropped or c in keep:
            continue
        auc = solo_auc(df[c], df[a.target])
        if auc > 0.93:
            dropped[c] = f"matches the outcome almost perfectly on its own ({auc:.2f}); likely recorded afterwards"
        elif not pd.api.types.is_numeric_dtype(df[c]) and df[c].nunique() > max(50, 0.5 * len(df)):
            dropped[c] = "different for almost every row"
    feats = [c for c in df.columns if c != a.target and c not in dropped]
    cut = int(len(df) * 0.8)
    tr, te = df.iloc[:cut], df.iloc[cut:]
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    hp = models_available()
    fit = dict(time_limit=a.time_limit, hyperparameters=hp, presets="medium_quality")
    pred = TabularPredictor(label=a.target, eval_metric="roc_auc", path=str(out / "exam"), verbosity=0).fit(tr[feats + [a.target]], **fit)
    p = pred.predict_proba(te[feats])[1].values
    y = te[a.target].values
    cuts = [float(np.quantile(p, 1 - q)) for q in np.cumsum(SHARES)[:-1]]
    band = np.select([p >= cuts[0], p >= cuts[1], p >= cuts[2]], BANDS[:3], BANDS[3])
    rep = {"rows": len(df), "train_rows": cut, "test_rows": len(te), "split": split, "yes_rate": float(df[a.target].mean()),
           "auc": float(roc_auc_score(y, p)), "top20_finds": capture(y, p), "columns_used": feats, "columns_left_out": dropped,
           "best_model": pred.model_best, "models_tried": list(hp), "band_cutoffs": cuts, "target": a.target, "id": a.id,
           "bands": [{"band": b, "rows": int((band == b).sum()), "predicted": float(p[band == b].mean()), "actual": float(y[band == b].mean())} for b in BANDS]}
    if a.baseline:
        col, _, how = a.baseline.partition(":")
        v = pd.to_numeric(te[col], errors="coerce")
        order = (-v if how == "asc" else v).fillna(-1e18).values
        rep["baseline"], rep["baseline_top20_finds"] = a.baseline, capture(y, order)
        if a.value:
            rep["baseline_top20_value"] = capture(te[a.value].values, order)
    if a.value:
        rep["top20_value"] = capture(te[a.value].values, p)
    imp = pred.feature_importance(te[feats + [a.target]].head(1500), subsample_size=1500, num_shuffle_sets=2, silent=True)
    rep["what_drives_it"] = [{"column": c, "weight": round(float(w), 4)} for c, w in imp["importance"].head(10).items()]
    if a.compare_to:
        old_rep = json.loads((Path(a.compare_to) / "report.json").read_text())
        old = TabularPredictor.load(str(Path(a.compare_to) / "exam"), verbosity=0)
        # Fair only on rows the older model never trained on: this exam set is newer than all of its data
        # when the new file simply extends the old one.
        po = old.predict_proba(te.reindex(columns=old_rep["columns_used"]))[1].values
        rep["compare"] = {"older": a.compare_to, "older_auc": float(roc_auc_score(y, po)), "older_top20_finds": capture(y, po),
                          "verdict": "use the new model" if rep["auc"] >= roc_auc_score(y, po) - 0.002 else "keep the older model"}
    TabularPredictor(label=a.target, eval_metric="roc_auc", path=str(out / "final"), verbosity=0).fit(df[feats + [a.target]], **fit)
    (out / "report.json").write_text(json.dumps(rep, indent=2))
    show = {k: rep[k] for k in rep if k not in ("columns_used", "band_cutoffs")}
    print(json.dumps(show, indent=2))


if __name__ == "__main__":
    main()
