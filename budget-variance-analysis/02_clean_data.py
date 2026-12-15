# 02_clean_data.py
# Cleans the raw ledger export, checks it against the budget's structure, and writes the
# tables used by the workbook, Power BI, and the web dashboard. Every fix is counted in
# results/cleaning_log.csv.

import pandas as pd

import config as cfg

log = []


def note(step, rows, detail):
    log.append({"step": step, "rows_affected": int(rows), "detail": detail})


# ---------------------------------------------------------------- ledger
gl = pd.read_csv(cfg.RAW / "gl_export.csv", dtype=str, keep_default_na=False)
note("Rows in raw export", len(gl), "data/raw/gl_export.csv")

dupes = gl.duplicated()
gl = gl[~dupes].copy()
note("Removed repeated rows", dupes.sum(), "Every column identical, including entry ID")
if gl.entry_id.duplicated().any():
    raise ValueError("Same entry ID on two different rows. Needs a person to look at it.")

# Dates: ISO in most rows, MM/DD/YYYY in the rest
us = gl.post_date.str.contains("/")
iso = pd.to_datetime(gl.post_date.where(~us), format="%Y-%m-%d")
gl["post_date"] = iso.fillna(pd.to_datetime(gl.post_date.where(us), format="%m/%d/%Y"))
note("Standardized date format", us.sum(), "MM/DD/YYYY to YYYY-MM-DD")

# Amounts: "$1,234.50" is text, and accounting parentheses mean negative
text_amt = gl.amount.str.contains(r"[$(]")
neg = gl.amount.str.startswith("(")
amt = pd.to_numeric(gl.amount.str.replace(r"[$,()]", "", regex=True))
gl["amount"] = amt.where(~neg, -amt)
note("Converted text amounts to numbers", text_amt.sum(), "Removed $ and commas; (1,234) became -1234")

# Codes are the source of truth. Names get looked up from them.
gl["account_name"] = gl.account_name.str.strip().str.replace(" and ", " & ")
name_to_code = {name: str(code) for code, (name, _) in cfg.ACCOUNTS.items()}
missing = gl.gl_account == ""
gl.loc[missing, "gl_account"] = gl.account_name.map(name_to_code)
note("Filled missing GL account codes", missing.sum(), "Looked up from the account name")

gl["cost_center"] = gl.cost_center.astype(int)
gl["gl_account"] = gl.gl_account.astype(int)
correct = gl.cost_center.map(lambda c: cfg.COST_CENTERS[c][1])
note("Standardized department names", (gl.department != correct).sum(),
     "Extra spaces, ALL CAPS, 'IT', and blanks; looked up from the cost center code")
gl["department"] = correct

unknown = ~gl.cost_center.isin(cfg.COST_CENTERS) | ~gl.gl_account.isin(cfg.ACCOUNTS)
if unknown.any() or gl[["post_date", "amount"]].isna().any().any():
    raise ValueError("Unmapped codes or blank values left after cleaning.")
note("Rows in clean ledger", len(gl), "data/clean/fact_actuals.csv")
note("Credits kept as negative amounts", (gl.amount < 0).sum(), "Refunds and vendor credits, not errors")

gl["month_start"] = gl.post_date.dt.to_period("M").dt.to_timestamp()

# ---------------------------------------------------------------- budget and revenue
budget = pd.read_csv(cfg.RAW / "budget.csv")
revenue = pd.read_csv(cfg.RAW / "revenue.csv")
for df, key in ((budget, ["fiscal_year", "month", "cost_center", "gl_account"]),
                (revenue, ["fiscal_year", "month", "channel"])):
    if df.duplicated(key).any():
        raise ValueError(f"Duplicate key in {key}")
    df["month_start"] = pd.to_datetime(dict(year=df.fiscal_year, month=df.month, day=1))

# ---------------------------------------------------------------- one row per cost center, account, month
actual = gl.groupby(["month_start", "cost_center", "gl_account"], as_index=False).amount.sum() \
    .rename(columns={"amount": "actual_amount"})
lines = pd.concat([budget[["cost_center", "gl_account"]], actual[["cost_center", "gl_account"]]]).drop_duplicates()
months = pd.DataFrame({"month_start": pd.date_range("2025-01-01", "2026-12-01", freq="MS")})
v = months.merge(lines, how="cross") \
    .merge(budget[["month_start", "cost_center", "gl_account", "budget_amount"]], how="left") \
    .merge(actual, how="left")
as_of = pd.Timestamp(cfg.AS_OF_YEAR, cfg.AS_OF_MONTH, 1)
closed = v.month_start <= as_of
v["budget_amount"] = v.budget_amount.fillna(0)
v.loc[closed, "actual_amount"] = v.actual_amount.fillna(0)      # closed month with no entries = $0
#                                                               # open months stay blank, not zero
v["actual_amount"] = v.actual_amount.round(2)
no_budget = (v.budget_amount == 0) & (v.actual_amount.fillna(0) != 0)
note("Line-months with spending but no budget", no_budget.sum(), "Kept; their % variance is shown as n/a")

v.insert(1, "fiscal_year", v.month_start.dt.year)
v.insert(2, "month", v.month_start.dt.month)
v.insert(3, "quarter", "Q" + v.month_start.dt.quarter.astype(str))
v["department"] = v.cost_center.map(lambda c: cfg.COST_CENTERS[c][1])
v["cost_center_name"] = v.cost_center.map(lambda c: cfg.COST_CENTERS[c][0])
v["category"] = v.gl_account.map(lambda a: cfg.ACCOUNTS[a][0])
v = v[["month_start", "fiscal_year", "quarter", "month", "department", "cost_center", "cost_center_name",
       "gl_account", "category", "budget_amount", "actual_amount"]]

# ---------------------------------------------------------------- dimensions
days = pd.DataFrame({"date": pd.date_range("2025-01-01", "2026-12-31")})        # daily, as Power BI expects
dim_date = days.assign(
    month_start=days.date.dt.to_period("M").dt.to_timestamp(), fiscal_year=days.date.dt.year,
    quarter="Q" + days.date.dt.quarter.astype(str), month_num=days.date.dt.month, month_name=days.date.dt.strftime("%b"))
dim_date["is_closed"] = (dim_date.month_start <= as_of).astype(int)
dim_cc = pd.DataFrame([(c, n, d) for c, (n, d) in cfg.COST_CENTERS.items()],
                      columns=["cost_center", "cost_center_name", "department"])
dim_acct = pd.DataFrame([(a, n, g) for a, (n, g) in cfg.ACCOUNTS.items()],
                        columns=["gl_account", "category", "category_group"])

# ---------------------------------------------------------------- save
cfg.CLEAN.mkdir(parents=True, exist_ok=True)
cfg.RESULTS.mkdir(exist_ok=True)
gl[["entry_id", "post_date", "month_start", "cost_center", "gl_account", "vendor", "amount"]] \
    .to_csv(cfg.CLEAN / "fact_actuals.csv", index=False)
budget[["month_start", "cost_center", "gl_account", "budget_amount"]].to_csv(cfg.CLEAN / "fact_budget.csv", index=False)
revenue[["month_start", "channel", "budget_revenue", "actual_revenue"]].to_csv(cfg.CLEAN / "fact_revenue.csv", index=False)
v.to_csv(cfg.CLEAN / "budget_vs_actual.csv", index=False)
dim_date.to_csv(cfg.CLEAN / "dim_date.csv", index=False)
dim_cc.to_csv(cfg.CLEAN / "dim_cost_center.csv", index=False)
dim_acct.to_csv(cfg.CLEAN / "dim_account.csv", index=False)
log = pd.DataFrame(log)
log.to_csv(cfg.RESULTS / "cleaning_log.csv", index=False)
print(log.to_string(index=False))
