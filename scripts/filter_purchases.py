"""Filter the cleaned HMDA loan file down to home-purchase loans.

Four filter steps in order: action_taken 1, total_units 1, occupancy_type 1,
loan_purpose 1. Each step reports the row count before and after. The steps are
appended to output/cleaning_log.md under "Filter steps" (replacing an earlier run).
Usage: python -I scripts/filter_purchases.py
"""
import pandas as pd

SRC = "data_clean/hmda_nwa_2020_2024_clean.csv"
OUT = "data_clean/hmda_nwa_purchases.csv"
LOG = "output/cleaning_log.md"
CONTROL = "loan_amount"

STEPS = [
    ("action_taken", "1", "loan originated"),
    ("total_units", "1", "one unit"),
    ("occupancy_type", "1", "principal residence"),
    ("loan_purpose", "1", "home purchase"),
]

df = pd.read_csv(SRC, dtype=str, keep_default_na=False)
lines = []
print(f"{'step':<44}{'before':>9}{'after':>9}{'cols':>6}{'control total':>20}")
for col, code, meaning in STEPS:
    before = len(df)
    df = df[df[col] == code]
    total = pd.to_numeric(df[CONTROL]).sum()
    print(f"keep {col} = {code} ({meaning})".ljust(44) + f"{before:>9}{len(df):>9}{df.shape[1]:>6}{total:>20,.0f}")
    lines.append(f"- {col}: kept rows where {col} is {code} ({meaning}); rows before {before}, "
                 f"after {len(df)}, removed {before - len(df)}. Columns {df.shape[1]}, "
                 f"control total {total:,.0f}.")

df.to_csv(OUT, index=False, lineterminator="\n")

log = open(LOG).read()
log = log.split("\n## Filter steps")[0].rstrip("\n")
log += "\n\n## Filter steps\n\n" + "\n".join(lines) + "\n"
open(LOG, "w", newline="\n").write(log)

rate = pd.to_numeric(df["interest_rate_num"].where(df["interest_rate_num"] != ""))
amount = pd.to_numeric(df[CONTROL])
print("\nmedian interest_rate_num by activity_year (rows, rows with a rate, median):")
for year, grp in df.groupby("activity_year"):
    r = rate[grp.index]
    print(f"  {year}  {len(grp):>7}  {int(r.notna().sum()):>7}  {r.median():.3f}")
print(f"all years: {len(df)} rows, {int(rate.notna().sum())} with a rate, median {rate.median():.3f}")
print(f"median loan_amount: {amount.median():,.0f}")
