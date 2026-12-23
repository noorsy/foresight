"""Write made-up collections files to sample/data/ for trying the workflow. Not real people or accounts."""
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import generate as g

out = Path(__file__).parent / "data"
out.mkdir(exist_ok=True)
today = date.today()


def with_outcome(acc, seed):
    o = g.make_outcomes(acc, seed)
    acc = g.add_leak_column(acc, o, seed + 1)
    df = g.public(acc).copy()
    df["paid"], df["amount_paid"] = o["outcome"].values, o["value"].values
    return df


hist = g.make_accounts(10000, today - timedelta(days=380), today - timedelta(days=45), 11, "A")
with_outcome(hist, 12).to_csv(out / "history.csv", index=False)
later = g.make_accounts(2500, today - timedelta(days=44), today - timedelta(days=15), 21, "B", drift=0.3)
with_outcome(later, 22).to_csv(out / "history_newer.csv", index=False)
new = g.make_accounts(1500, today - timedelta(days=14), today, 31, "C", drift=0.3)
g.public(new).to_csv(out / "new_accounts.csv", index=False)
calls = g.make_calls(hist, 13).merge(g.public(hist).drop(columns=["snapshot_date"]), on="account_id")
calls.to_csv(out / "call_attempts.csv", index=False)
print("wrote", *(p.name for p in sorted(out.glob("*.csv"))))
