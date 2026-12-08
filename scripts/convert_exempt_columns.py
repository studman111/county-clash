"""Convert the numeric columns of the HMDA loan file that contain the code Exempt.

Each column is one cleaning step: a new column <name>_num holds the number, with
Exempt and blank as missing. The original column is kept. No row is removed.
Usage: python -I scripts/convert_exempt_columns.py
"""
import hashlib
import pandas as pd

RAW = "data_raw/hmda_lar_nwa_2020_2024_2026-10-27.csv.gz"
CLEAN = "data_clean/hmda_nwa_2020_2024_clean.csv"
LOG = "output/cleaning_log.md"
CODES = "data_raw/hmda_codes_2026-10-27.csv"
FILERS = "data_raw/hmda_filers_nwa_2020_2024_2026-10-27.csv"
CONTROL = "loan_amount"

# Columns that contain Exempt. debt_to_income_ratio also holds brackets (<20%,
# 20%-<30%, ...); they are not numbers and become missing, counted separately.
COLUMNS = [
    "loan_to_value_ratio", "interest_rate", "rate_spread", "total_loan_costs",
    "total_points_and_fees", "origination_charges", "discount_points",
    "lender_credits", "loan_term", "prepayment_penalty_term", "intro_rate_period",
    "property_value", "multifamily_affordable_units", "debt_to_income_ratio",
]


def control_total(df):
    return pd.to_numeric(df[CONTROL]).sum()


df = pd.read_csv(RAW, dtype=str, keep_default_na=False)
raw_sha = hashlib.sha256(open(RAW, "rb").read()).hexdigest()
start_total = control_total(df)
log = ["# Cleaning log", "",
       f"Source: {RAW} (SHA-256 {raw_sha}); {len(df)} rows. Control total: sum of {CONTROL}.", ""]
print(f"{'step':<32}{'rows':>9}{'cols':>6}{'control total':>20}{'Exempt':>8}{'blank':>8}{'bracket':>8}{'numbers':>9}")
print(f"{'start':<32}{len(df):>9}{df.shape[1]:>6}{start_total:>20,.0f}")

for col in COLUMNS:
    raw = df[col]
    n_exempt = int((raw == "Exempt").sum())
    blank = raw.str.strip() == ""
    n_blank = int(blank.sum())
    num = pd.to_numeric(raw.where((raw != "Exempt") & ~blank), errors="coerce")
    df[col + "_num"] = num
    n_num = int(num.notna().sum())
    n_bracket = len(df) - n_exempt - n_blank - n_num
    assert n_bracket == 0 or col == "debt_to_income_ratio"
    total = control_total(df)
    assert total == start_total
    print(f"{col:<32}{len(df):>9}{df.shape[1]:>6}{total:>20,.0f}{n_exempt:>8}{n_blank:>8}{n_bracket:>8}{n_num:>9}")
    brackets = f", {n_bracket} bracket values" if n_bracket else ""
    log.append(f"- {col}: new column {col}_num holds the number; {n_exempt} Exempt, "
               f"{n_blank} blank{brackets} set to missing; {n_exempt + n_blank + n_bracket} rows affected "
               f"({n_num} rows hold a number). Rows {len(df)}, columns {df.shape[1]}, "
               f"control total {total:,.0f}.")

# Age brackets: the codes 8888 (not applicable) and 9999 (no co-applicant) are not
# ages; they become missing in the new column. The bracket text is kept as it is.
AGE_CODES = {"8888": "not applicable", "9999": "no co-applicant"}
print()
for col, new in [("applicant_age", "applicant_age_clean"),
                 ("co-applicant_age", "co_applicant_age_clean")]:
    raw = df[col]
    counts = {code: int((raw == code).sum()) for code in AGE_CODES}
    df[new] = raw.where(~raw.isin(AGE_CODES), "")
    affected = sum(counts.values())
    assert int((df[new] == "").sum()) == affected + int((raw == "").sum())
    total = control_total(df)
    assert total == start_total
    print(f"{new:<32}{len(df):>9}{df.shape[1]:>6}{total:>20,.0f}  8888: {counts['8888']}  9999: {counts['9999']}")
    log.append(f"- {col}: new column {new} keeps the bracket; code 8888 "
               f"({AGE_CODES['8888']}) {counts['8888']} rows and code 9999 "
               f"({AGE_CODES['9999']}) {counts['9999']} rows set to missing; {affected} rows affected. "
               f"Rows {len(df)}, columns {df.shape[1]}, control total {total:,.0f}.")

# Debt-to-income bucket: published brackets are kept, the whole numbers 36 to 49
# go into one bracket 36%-49%, and Exempt and blank become missing.
BUCKET_ORDER = ["<20%", "20%-<30%", "30%-<36%", "36%-49%", "50%-60%", ">60%"]
raw = df["debt_to_income_ratio"]
whole = raw.str.fullmatch(r"\d+")
assert raw[whole].astype(int).between(36, 49).all()
missing = (raw == "Exempt") | (raw.str.strip() == "")
bucket = raw.where(~whole & ~missing, "")
bucket[whole] = "36%-49%"
assert set(bucket.unique()) - {""} <= set(BUCKET_ORDER)
df["dti_bucket"] = bucket
total = control_total(df)
assert total == start_total
counts = bucket.value_counts()
n_whole = int(whole.sum())
n_exempt = int((raw == "Exempt").sum())
n_blank = int((raw.str.strip() == "").sum())
print()
print(f"{'dti_bucket':<32}{len(df):>9}{df.shape[1]:>6}{total:>20,.0f}")
for b in BUCKET_ORDER:
    print(f"  {b:<12}{int(counts.get(b, 0)):>9}")
print(f"  {'missing':<12}{n_exempt + n_blank:>9}  (Exempt {n_exempt}, blank {n_blank})")
log.append(f"- debt_to_income_ratio: new column dti_bucket keeps the published brackets, puts "
           f"{n_whole} whole numbers (36 to 49) into 36%-49%, and sets {n_exempt} Exempt and "
           f"{n_blank} blank to missing; {n_whole + n_exempt + n_blank} rows affected. "
           f"Rows {len(df)}, columns {df.shape[1]}, control total {total:,.0f}.")

# Code labels: one <field>_label column per field of the codes file, placed right
# after its code column. A code with no label would be left missing and counted.
codes = pd.read_csv(CODES, dtype=str, keep_default_na=False)
print()
unlabelled = {}
for field, grp in codes.groupby("field", sort=False):
    labels = dict(zip(grp["code"], grp["label"]))
    new = field + "_label"
    label_col = df[field].map(labels).fillna("")
    df.insert(df.columns.get_loc(field) + 1, new, label_col)
    n_unlabelled = int((label_col == "").sum())
    unlabelled[field] = n_unlabelled
    total = control_total(df)
    assert total == start_total
    print(f"{new:<32}{len(df):>9}{df.shape[1]:>6}{total:>20,.0f}  rows without a label: {n_unlabelled}")
    log.append(f"- {field}: new column {new} next to {field} holds the label from the codes file; "
               f"{len(df) - n_unlabelled} rows labelled, {n_unlabelled} rows without a label "
               f"({len(labels)} codes in the codes file). Rows {len(df)}, columns {df.shape[1]}, "
               f"control total {total:,.0f}.")
print("\naction_taken label counts:")
print(df["action_taken_label"].value_counts().to_string())

# Income in dollars: income is in thousands of dollars, so income_dollars is income
# times 1000. Blank stays missing; zero and negative incomes are kept and counted.
income = pd.to_numeric(df["income"].where(df["income"].str.strip() != ""), errors="raise")
df["income_dollars"] = income * 1000
n_income_blank = int(income.isna().sum())
n_income_le0 = int((income <= 0).sum())
total = control_total(df)
assert total == start_total
print()
print(f"{'income_dollars':<32}{len(df):>9}{df.shape[1]:>6}{total:>20,.0f}")
print(f"  blank income: {n_income_blank}; zero or negative income: {n_income_le0} "
      f"(zero {int((income == 0).sum())}, negative {int((income < 0).sum())})")
print(f"  median income (thousands): {income.median():,.1f}; in dollars: {df['income_dollars'].median():,.0f}")
log.append(f"- income: new column income_dollars holds income times 1000; {len(df) - n_income_blank} rows converted, "
           f"{n_income_blank} blank left missing; {n_income_le0} rows have income zero or negative and were kept. "
           f"Rows {len(df)}, columns {df.shape[1]}, control total {total:,.0f}.")

# Lender: each lei gets its most recent name (the name in its latest activity_year
# in the filers file). A loan row whose lei is not in the filers file is left missing.
filers = pd.read_csv(FILERS, dtype=str, keep_default_na=False)
n_names = filers.groupby("lei")["name"].nunique()
n_leis, n_changed = len(n_names), int((n_names > 1).sum())
latest = filers.sort_values("activity_year").groupby("lei")["name"].last()
df["lender"] = df["lei"].map(latest).fillna("")
n_noname = int((df["lender"] == "").sum())
total = control_total(df)
assert total == start_total
print()
print(f"{'lender':<32}{len(df):>9}{df.shape[1]:>6}{total:>20,.0f}")
print(f"  lenders in filers file: {n_leis}; with more than one name: {n_changed}; loan rows with no name: {n_noname}")
print("  top five lenders by loan rows:")
for name, n in df["lender"].value_counts().head(5).items():
    print(f"    {n:>8}  {name}")
log.append(f"- lei: new column lender holds each lender's most recent name from the filers file; "
           f"{len(df) - n_noname} rows named, {n_noname} rows without a name; {n_changed} of {n_leis} lenders "
           f"have more than one name across the years. Rows {len(df)}, columns {df.shape[1]}, "
           f"control total {total:,.0f}.")

df.to_csv(CLEAN, index=False, lineterminator="\n")
log.append("")
open(LOG, "w", newline="\n").write("\n".join(log) + "\n")
print("median interest_rate_num:", df["interest_rate_num"].median())
