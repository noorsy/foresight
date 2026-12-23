"""Score new rows with a trained model.

  uv run python tools/score.py --model models/v1 --data new_accounts.csv --out scores.csv \\
      [--size balance] [--reach models/reach --hours 8-20]

Writes one row per record, best first: id, chance (0-1), band, the two main reasons for the score,
expected value when --size is given (chance x size: a guide for ordering, not a forecast), and the best
two-hour window to reach the person when --reach points at a model trained on past contact attempts
(target = connected, with an `hour` column among its inputs).
"""
import argparse
import json
import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")


def pretty(name: str) -> str:
    w = re.sub(r"\bdpd\b", "days past due", name.replace("_", " ").strip(), flags=re.I)
    w = re.sub(r"(\d+)d\b", r"\1 days", w)
    return w[:1].upper() + w[1:]


def fmt(v) -> str:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "not recorded"
    if isinstance(v, (bool, np.bool_)):
        return "yes" if v else "no"
    if isinstance(v, (int, np.integer)) or (isinstance(v, float) and float(v).is_integer()):
        return f"{int(v):,}"
    return f"{v:,.2f}" if isinstance(v, float) else str(v)


def reasons(pred, df, cols, band):
    """Two inputs that pushed each score most in its direction, read from the CatBoost model inside
    the blend. A close guide to the blended score, not an exact breakdown of it."""
    from catboost import Pool
    name = next((m for m in pred.model_names() if m.startswith("CatBoost")), None)
    if not name:
        return None
    wrapper = pred._trainer.load_model(name)
    X = wrapper.preprocess(pred.transform_features(df.reindex(columns=cols)))
    inner = wrapper.model
    shap = inner.get_feature_importance(Pool(X, cat_features=inner.get_cat_feature_indices()), type="ShapValues")[:, :-1]
    names, out = list(X.columns), []
    for i in range(len(df)):
        sign = 1 if band[i] in ("High", "Medium") else -1
        top = [j for j in np.argsort(-sign * shap[i]) if sign * shap[i][j] > 0][:2]
        out.append(" · ".join(f"{pretty(names[j])}: {fmt(df.iloc[i][names[j]]) if names[j] in df.columns else ''}" for j in top))
    return out


def window(h: int) -> str:
    def one(x):
        return f"{(x - 1) % 12 + 1} {'am' if x < 12 else 'pm'}"
    return f"{one(h)}–{one(h + 2)}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True); ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--size", help="column with the size of each record, e.g. balance")
    ap.add_argument("--reach", help="folder of a model trained on contact attempts (target: connected)")
    ap.add_argument("--hours", default="8-20", help="first and last permitted start hour, local time")
    ap.add_argument("--hour-col", default="hour")
    a = ap.parse_args()
    from autogluon.tabular import TabularPredictor
    rep = json.loads((Path(a.model) / "report.json").read_text())
    df = pd.read_csv(a.data)
    cols = rep["columns_used"]
    missing = [c for c in cols if c not in df.columns]
    pred = TabularPredictor.load(str(Path(a.model) / "final"), verbosity=0)
    # A stray text value in a number column (for example "N/A") becomes empty instead of stopping the run.
    for c in pred.feature_metadata_in.get_features(valid_raw_types=["int", "float"]):
        if c in df.columns and df[c].dtype == object:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    p = pred.predict_proba(df.reindex(columns=cols))[1].values
    c = rep["band_cutoffs"]
    band = np.select([p >= c[0], p >= c[1], p >= c[2]], ["High", "Medium", "Low"], "Very low")
    out = pd.DataFrame({"chance": np.round(p, 4), "band": band})
    if rep.get("id") and rep["id"] in df.columns:
        out.insert(0, rep["id"], df[rep["id"]].values)
    notes = []
    try:
        why = reasons(pred, df, cols, band)
        if why:
            out["main_reasons"] = why
    except Exception as e:  # reasons are a convenience; never fail scoring over them
        notes.append(f"reasons unavailable: {type(e).__name__}")
    sort = "chance"
    if a.size and a.size in df.columns:
        out[a.size] = pd.to_numeric(df[a.size], errors="coerce").values
        out["expected_value"] = np.round(p * pd.to_numeric(df[a.size], errors="coerce").fillna(0).values, 2)
        sort = "expected_value"
    if a.reach:
        rrep = json.loads((Path(a.reach) / "report.json").read_text())
        if a.hour_col not in rrep["columns_used"]:
            notes.append(f"reach model has no '{a.hour_col}' input; best time skipped")
        else:
            rp = TabularPredictor.load(str(Path(a.reach) / "final"), verbosity=0)
            lo, hi = (int(x) for x in a.hours.split("-"))
            hours = list(range(lo, hi + 1))
            base = df.reindex(columns=rrep["columns_used"])
            grid = np.column_stack([rp.predict_proba(base.assign(**{a.hour_col: h}))[1].values for h in hours])
            two = (grid[:, :-1] + grid[:, 1:]) / 2 if len(hours) > 1 else grid
            idx = two.argmax(axis=1)
            out["best_time"] = [window(hours[i]) for i in idx]
            out["chance_to_reach"] = np.round(two[np.arange(len(df)), idx], 4)
    out = out.sort_values(sort, ascending=False)
    # Spreadsheets run cells that start with = + - @ as formulas. Put a quote in front of such text.
    risky = ("=", "+", "-", "@", "\t", "\r")
    safe = lambda v: "'" + v if isinstance(v, str) and v.startswith(risky) else v
    for c in out.columns:
        if out[c].dtype == object:
            out[c] = out[c].map(safe)
    out.columns = [safe(str(c)) for c in out.columns]
    out.to_csv(a.out, index=False)
    print(json.dumps({"scored": len(out), "by_band": out["band"].value_counts().to_dict(), "ordered_by": sort,
                      "columns": list(out.columns), "columns_missing_from_file": missing, "notes": notes, "wrote": a.out}, indent=2))


if __name__ == "__main__":
    main()
