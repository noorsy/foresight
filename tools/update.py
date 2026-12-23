"""Keep a prediction project up to date from a local folder.

First run (creates the folders and remembers the settings):
  uv run python tools/update.py --project ~/foresight-projects/collections \\
      --target paid --id account_id --date snapshot_date --drop name,phone,age \\
      --baseline dpd:asc --value amount_paid --size balance

Every later run:
  uv run python tools/update.py --project ~/foresight-projects/collections

Folders inside the project:
  history/   CSVs of records WITH the outcome. Drop new files here as results come in.
  to_score/  CSVs of records WITHOUT the outcome. Each gets a scores file.
  scores/    One <name>_scores.csv per file in to_score/, best first.
  models/    v1, v2, ... The settings file records which one is in use.

Each run: if history changed, train a new model on all of it (oldest 80% teach, newest 20% are the
exam) and compare it with the model in use on the same exam rows; switch only if it is at least as
good. Then score every file in to_score/ with the model in use.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = ("target", "id", "date", "drop", "baseline", "value", "size", "time_limit")


def run(script, *args):
    r = subprocess.run([sys.executable, str(HERE / script), *map(str, args)], capture_output=True, text=True)
    if r.returncode != 0:
        tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["unknown error"]
        raise SystemExit(tail[0])
    return json.loads(r.stdout[r.stdout.index("{"):])


def fingerprint(folder: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(folder.glob("*.csv")):
        h.update(f"{f.name}:{f.stat().st_size}:{int(f.stat().st_mtime)}".encode())
    return h.hexdigest()[:16]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    for k in SETTINGS:
        ap.add_argument("--" + k.replace("_", "-"))
    ap.add_argument("--retrain", action="store_true", help="train again even if history has not changed")
    a = ap.parse_args()
    proj = Path(a.project).expanduser()
    for d in ("history", "to_score", "scores", "models"):
        (proj / d).mkdir(parents=True, exist_ok=True)
    cfg_path = proj / "project.json"
    cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {"versions": [], "current": None, "history_fingerprint": None}
    changed_settings = False
    for k in SETTINGS:
        v = getattr(a, k)
        if v is not None and cfg.get(k) != v:
            cfg[k], changed_settings = v, True
    if not cfg.get("target"):
        raise SystemExit("First run needs --target (the outcome column). See --help.")
    out = {"project": str(proj)}
    hist_files = sorted(f.name for f in (proj / "history").glob("*.csv"))
    fp = fingerprint(proj / "history")
    if not hist_files:
        out["training"] = f"No files in {proj / 'history'} yet. Put CSVs with the outcome column '{cfg['target']}' there."
    elif fp != cfg.get("history_fingerprint") or changed_settings or a.retrain or not cfg.get("current"):
        n = len(cfg["versions"]) + 1
        mdir = proj / "models" / f"v{n}"
        args = ["--data", proj / "history", "--target", cfg["target"], "--out", mdir, "--time-limit", cfg.get("time_limit") or 120]
        for k in ("id", "date", "drop", "baseline", "value"):
            if cfg.get(k):
                args += ["--" + k, cfg[k]]
        # A change of settings (for example a column the user removed) must take effect: no comparison then.
        if cfg.get("current") and not changed_settings:
            args += ["--compare-to", proj / "models" / cfg["current"]]
        rep = run("train.py", *args)
        cmp = rep.get("compare")
        new_cols = []
        if cfg.get("current"):
            prev = json.loads((proj / "models" / cfg["current"] / "report.json").read_text())
            seen = set(prev.get("columns_used", [])) | set(prev.get("columns_left_out", {}))
            new_cols = [c for c in json.loads((mdir / "report.json").read_text()).get("columns_used", []) if c not in seen]
        use = cmp is None or cmp["verdict"] == "use the new model"
        cfg["versions"].append({"version": f"v{n}", "rows": rep["rows"], "top20_finds": rep["top20_finds"], "auc": rep["auc"]})
        if use:
            cfg["current"] = f"v{n}"
        cfg["history_fingerprint"] = fp
        out["training"] = {"trained": f"v{n}", "history_files": hist_files, "rows": rep["rows"], "learned_from": rep["train_rows"],
                           "tested_on": rep["test_rows"], "split": rep["split"], "yes_rate": rep["yes_rate"],
                           "top20_finds": rep["top20_finds"], "baseline_top20_finds": rep.get("baseline_top20_finds"),
                           "top20_value": rep.get("top20_value"), "baseline_top20_value": rep.get("baseline_top20_value"),
                           "bands": rep["bands"], "what_drives_it": rep["what_drives_it"][:6], "columns_left_out": rep["columns_left_out"],
                           "new_columns_now_used": new_cols, "compared_with_model_in_use": cmp, "model_in_use": cfg["current"]}
    else:
        out["training"] = f"History unchanged; still using {cfg['current']}."
    cfg_path.write_text(json.dumps(cfg, indent=2))
    scored = []
    if cfg.get("current"):
        for f in sorted((proj / "to_score").glob("*.csv")):
            dest = proj / "scores" / f"{f.stem}_scores.csv"
            args = ["--model", proj / "models" / cfg["current"], "--data", f, "--out", dest]
            if cfg.get("size"):
                args += ["--size", cfg["size"]]
            r = run("score.py", *args)
            scored.append({"file": f.name, "records": r["scored"], "by_band": r["by_band"], "wrote": str(dest),
                           "columns_missing": r["columns_missing_from_file"]})
    out["scored"] = scored or f"Nothing to score. Put CSVs without the outcome in {proj / 'to_score'}."
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
