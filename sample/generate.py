"""Demo data: made-up debt-collection accounts with realistic patterns. Nothing here is a real person
or account. Collections is only the example; the engine itself knows nothing about it."""
from datetime import date, timedelta

import numpy as np
import pandas as pd

FIRST = ["Ava", "Liam", "Maya", "Noah", "Zoe", "Ethan", "Ivy", "Omar", "Lena", "Ravi", "Nina", "Caleb", "Tara", "Jonas", "Elsa", "Kofi"]
LAST = ["Reyes", "Okafor", "Lindqvist", "Marsh", "Tanaka", "Doyle", "Petrov", "Abara", "Fenn", "Castell", "Imani", "Novak", "Hale", "Quint"]
DEBT = ["Credit card", "Personal loan", "Auto loan", "Medical", "Utility"]
DEBT_EFFECT = {"Credit card": 0.15, "Personal loan": 0.0, "Auto loan": 0.35, "Medical": -0.45, "Utility": 0.25}
EMPLOY = ["Employed", "Self-employed", "Unemployed", "Retired", None]
ZONES = ["America/New_York", "America/Chicago", "America/Denver", "America/Los_Angeles"]


def _sig(x):
    return 1 / (1 + np.exp(-x))


def make_accounts(n: int, first_day: date, last_day: date, seed: int, prefix: str, drift: float = 0.0) -> pd.DataFrame:
    """Accounts as they looked on their snapshot date. Hidden columns start with '_'."""
    r = np.random.default_rng(seed)
    span = max((last_day - first_day).days, 0)
    days = np.sort(r.integers(0, span + 1, n))
    df = pd.DataFrame({
        "account_id": [f"{prefix}{i:06d}" for i in range(n)],
        "snapshot_date": [(first_day + timedelta(days=int(d))).isoformat() for d in days],
        "name": [f"{r.choice(FIRST)} {r.choice(LAST)}" for _ in range(n)],
        "phone": [f"555-01{r.integers(0, 100):02d}-{r.integers(0, 10000):04d}" for _ in range(n)],
        "age": r.integers(21, 76, n),
        "time_zone": r.choice(ZONES, n, p=[0.4, 0.3, 0.1, 0.2]),
        "debt_type": r.choice(DEBT, n, p=[0.4, 0.25, 0.1, 0.15, 0.1]),
        "employment": r.choice(EMPLOY, n, p=[0.45, 0.1, 0.15, 0.1, 0.2]),
    })
    df["original_balance"] = np.round(np.exp(r.normal(7.6, 0.9, n)).clip(150, 60000), 2)
    df["balance"] = np.round(df["original_balance"] * r.uniform(0.35, 1.0, n), 2)
    df["dpd"] = (r.gamma(2.0, 55, n) + 10).astype(int).clip(10, 720)
    df["months_on_book"] = r.integers(3, 96, n)
    payer = r.beta(1.2, 4.0, n)  # hidden willingness to pay
    df["payments_last_90d"] = r.binomial(3, (payer * 0.9).clip(0, 1))
    df["payments_last_365d"] = df["payments_last_90d"] + r.binomial(9, (payer * 0.8).clip(0, 1))
    never = df["payments_last_365d"] == 0
    df["days_since_last_payment"] = np.where(
        df["payments_last_90d"] > 0, r.integers(1, 90, n), np.where(never, np.nan, r.integers(91, 365, n)))
    df["promises_made"] = r.binomial(4, 0.35, n)
    df["promises_kept"] = r.binomial(df["promises_made"], (payer * 1.6).clip(0.02, 0.95))
    reach = r.beta(2, 5, n)  # hidden: how reachable
    df["contact_attempts_30d"] = r.poisson(4, n)
    df["right_party_contacts_30d"] = r.binomial(df["contact_attempts_30d"], reach)
    df["hardship_flag"] = r.random(n) < 0.12
    df["dispute_flag"] = r.random(n) < 0.04
    df["do_not_call"] = r.random(n) < 0.03
    emp = df["employment"].map({"Employed": 0.45, "Self-employed": 0.2, "Unemployed": -0.7, "Retired": 0.1}).fillna(0.0)
    logit = (-2.15 + 0.6 * df["payments_last_90d"] + 0.08 * (df["payments_last_365d"] - df["payments_last_90d"])
             + 1.0 * np.where(df["promises_made"] > 0, df["promises_kept"] / df["promises_made"].clip(lower=1), 0.0)
             - 0.007 * (df["dpd"] - 60) - 0.00005 * df["balance"] + 0.35 * df["right_party_contacts_30d"].clip(upper=3)
             + df["debt_type"].map(DEBT_EFFECT) + emp - (0.8 + drift) * df["hardship_flag"] - 1.3 * df["dispute_flag"]
             - 0.002 * df["days_since_last_payment"].fillna(400) + drift * 0.5 * (df["debt_type"] == "Medical"))
    df["_p_pay"] = _sig(logit)
    df["_reach"] = reach
    return df


def make_outcomes(acc: pd.DataFrame, seed: int, outcome_day: date | None = None) -> pd.DataFrame:
    r = np.random.default_rng(seed)
    paid = r.random(len(acc)) < acc["_p_pay"].values
    share = r.beta(2.0, 2.5, len(acc)) * np.where(acc["balance"].values < 1500, 1.3, 0.8)
    amount = np.where(paid, np.round(acc["balance"].values * share.clip(0.05, 1.0), 2), 0.0)
    when = [(date.fromisoformat(d) + timedelta(days=14)).isoformat() if outcome_day is None else outcome_day.isoformat()
            for d in acc["snapshot_date"]]
    return pd.DataFrame({"account_id": acc["account_id"].values, "outcome": paid.astype(int), "value": amount, "outcome_date": when})


def add_leak_column(acc: pd.DataFrame, out: pd.DataFrame, seed: int) -> pd.DataFrame:
    """A column recorded AFTER the outcome, as real exports often contain. The product must block it."""
    r = np.random.default_rng(seed)
    acc = acc.copy()
    paid = out["outcome"].values.astype(bool)
    acc["disposition_after_call"] = np.where(
        paid, r.choice(["Paid", "Promise kept", "Paid"], len(acc)), r.choice(["No answer", "Refused", "Promise broken", "Callback"], len(acc)))
    return acc


def make_calls(acc: pd.DataFrame, seed: int, per_account=(1, 4), within_days: int = 30) -> pd.DataFrame:
    """Past call attempts with the debtor's local hour and whether a person was reached."""
    r = np.random.default_rng(seed)
    rows = []
    emp = acc["employment"].fillna("Unknown").values
    for i, (aid, snap, reach) in enumerate(zip(acc["account_id"], acc["snapshot_date"], acc["_reach"])):
        for _ in range(r.integers(per_account[0], per_account[1] + 1)):
            hour = int(r.integers(8, 21))
            lift = 1.0
            if emp[i] in ("Employed", "Self-employed"):
                lift = 2.1 if 17 <= hour <= 19 else (0.55 if 9 <= hour <= 16 else 1.0)
            elif emp[i] in ("Retired", "Unemployed"):
                lift = 1.9 if 10 <= hour <= 12 else (0.7 if hour >= 18 else 1.0)
            connected = r.random() < min(0.95, reach * lift * 1.25)
            day = date.fromisoformat(snap) - timedelta(days=int(r.integers(0, within_days)))
            rows.append((aid, f"{day.isoformat()}T{hour:02d}:{r.integers(0, 60):02d}:00", hour, int(connected),
                         "Reached" if connected else "No answer"))
    return pd.DataFrame(rows, columns=["account_id", "attempted_at", "hour", "connected", "result"])


def public(acc: pd.DataFrame) -> pd.DataFrame:
    return acc[[c for c in acc.columns if not c.startswith("_")]]


DEMO_PROJECT = dict(name="Foresight", record_word="account", id_column="account_id", goal="Pays within 14 days of the first call",
                    yes_label="Paid", no_label="Not paid", value_label="Amount paid", size_column="balance",
                    baseline={"column": "dpd", "lowest_first": True}, attempt_word="call")
