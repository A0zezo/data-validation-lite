import time

import numpy as np
import pandas as pd

from dvalidate import Check, Schema, ValidationError


def build(n=2000, seed=0):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "order_id": np.arange(1, n + 1),
        "amount": np.round(rng.gamma(2.0, 30.0, size=n), 2),
        "status": rng.choice(["paid", "refunded", "pending"], size=n, p=[0.7, 0.1, 0.2]),
        "email": [f"user{i}@shop.com" for i in range(n)],
    })
    # plant the problems a real feed produces
    df.loc[[3, 17, 401], "amount"] = -12.5
    df.loc[[8, 9, 55, 700, 1500], "status"] = "cancelled"
    df.loc[[10, 11], "order_id"] = 10          # one duplicated id, both rows
    df.loc[[22, 23], "order_id"] = 22
    df.loc[[40, 41], "email"] = None
    df["debug_flag"] = 0
    return df


SCHEMA = Schema([
    Check("order_id", kind="int", nullable=False, unique=True, min=1),
    Check("amount", kind="number", nullable=False, min=0.0, max=5000.0),
    Check("status", kind="str", nullable=False, allowed={"paid", "refunded", "pending"}),
    Check("email", kind="str", nullable=False, regex=r"[^@\s]+@[^@\s]+\.[a-z]+"),
], allow_extra_columns=False, min_rows=1)

df = build()
print(f"feed: {len(df)} rows, {len(df.columns)} columns "
      f"(planted: 3 negative amounts, 5 bad statuses, two ids with 3 rows each, 2 null emails, 1 extra column)")
print()
report = SCHEMA.validate(df)
print(report.summary())

try:
    report.raise_if_failed()
except ValidationError as exc:
    print(f"\nraise_if_failed -> ValidationError with {len(exc.report.failures)} failures")

fixed = df.copy()
fixed.loc[fixed["amount"] < 0, "amount"] = 0.0
fixed.loc[~fixed["status"].isin({"paid", "refunded", "pending"}), "status"] = "pending"
fixed.loc[fixed["order_id"].duplicated(keep="first"), "order_id"] = np.arange(9001, 9001 + fixed["order_id"].duplicated(keep="first").sum())
fixed["email"] = fixed["email"].fillna("unknown@shop.com")
fixed = fixed.drop(columns=["debug_flag"])
print("\nafter fixing the feed:")
print(SCHEMA.validate(fixed).summary())

big = build(n=200_000, seed=1)
t0 = time.perf_counter()
big_report = SCHEMA.validate(big)
ms = (time.perf_counter() - t0) * 1000
print(f"\n200,000 rows: {ms:.0f} ms, ok={big_report.ok}, "
      f"failure rules: {sorted({f.rule for f in big_report.failures})}")
