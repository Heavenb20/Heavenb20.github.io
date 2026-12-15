# 03_forecast.py
# Compares four simple forecast methods on months that already happened. The method is picked
# on FY2025 only, then checked on FY2026 months it wasn't picked on. The winner builds the
# 3+9, 6+6, and 9+3 forecasts for FY2026.
# ("6+6" = 6 months of actuals plus 6 months of forecast.)

import pandas as pd

import config as cfg

KEY = ["cost_center", "gl_account"]
v = pd.read_csv(cfg.CLEAN / "budget_vs_actual.csv", parse_dates=["month_start"])


def forecast(year, cutoff, method):
    """Forecast every month after `cutoff` using only that year's budget and the actuals through `cutoff`."""
    y = v[v.fiscal_year == year]
    past, future = y[y.month <= cutoff], y[y.month > cutoff].copy()
    if method == "Last 3 months vs. budget":
        past = past[past.month > cutoff - 3]
    totals = past.groupby(KEY)[["budget_amount", "actual_amount"]].sum()
    if method == "Budget as is":
        future["forecast_amount"] = future.budget_amount
    elif method == "Average month so far":
        avg = (totals.actual_amount / cutoff).rename("avg")
        future["forecast_amount"] = future.merge(avg, on=KEY, how="left")["avg"].to_numpy()
    else:
        # Remaining budget x how the line has run against budget so far.
        # No budget means no ratio, so a one-time unbudgeted cost isn't projected forward.
        ratio = (totals.actual_amount / totals.budget_amount.where(totals.budget_amount != 0)).fillna(0).rename("r")
        future["forecast_amount"] = future.budget_amount * future.merge(ratio, on=KEY, how="left")["r"].to_numpy()
    future["forecast_amount"] = future.forecast_amount.round(2)
    return future


METHODS = ["Budget as is", "Average month so far", "Year to date vs. budget", "Last 3 months vs. budget"]

# ---------------------------------------------------------------- backtest
# Error = sum of absolute misses / sum of actuals (WAPE), by department and month.
tests = []
for label, year, cutoff in [("2025 after Mar", 2025, 3), ("2025 after Jun", 2025, 6), ("2025 after Sep", 2025, 9),
                            ("2026 after Mar", 2026, 3), ("2026 after Jun", 2026, 6)]:
    for method in METHODS:
        f = forecast(year, cutoff, method)
        f = f[f.actual_amount.notna()]
        g = f.groupby(["department", "month"])[["forecast_amount", "actual_amount"]].sum()
        miss = (g.forecast_amount - g.actual_amount)
        tests.append({"test": label, "method": method, "months_tested": f.month.nunique(),
                      "wape_pct": round(miss.abs().sum() / g.actual_amount.sum() * 100, 2),
                      "bias_pct": round(miss.sum() / g.actual_amount.sum() * 100, 2)})
tests = pd.DataFrame(tests)
tests.to_csv(cfg.RESULTS / "forecast_backtest.csv", index=False)
print(tests.pivot(index="test", columns="method", values="wape_pct").to_string())

picked_on = tests[tests.test.str.startswith("2025")].groupby("method").wape_pct.mean().sort_values()
checked_on = tests[tests.test.str.startswith("2026")].groupby("method").wape_pct.mean()
best = picked_on.index[0]
print("\nAverage error (%): picked on 2025, checked on 2026")
print(pd.DataFrame({"2025": picked_on, "2026": checked_on}).round(2).sort_values("2025").to_string())

# ---------------------------------------------------------------- FY2026 forecasts
parts = []
for cutoff in (3, 6, 9):
    f = forecast(cfg.AS_OF_YEAR, cutoff, best)
    parts.append(f.assign(version=f"{cutoff}+{12 - cutoff}"))
fc = pd.concat(parts)[["version", "month_start", "cost_center", "gl_account", "forecast_amount"]]
fc.to_csv(cfg.CLEAN / "fact_forecast.csv", index=False)

# Full-year outlook under each method, to show how much the choice matters
year = v[v.fiscal_year == cfg.AS_OF_YEAR]
ytd, full_budget = year.actual_amount.sum(), year.budget_amount.sum()
outlook = pd.DataFrame([{"method": m, "used": m == best,
                         "full_year_outlook": round(ytd + forecast(cfg.AS_OF_YEAR, cfg.AS_OF_MONTH, m).forecast_amount.sum(), 2)}
                        for m in METHODS])
outlook["variance_to_budget"] = (outlook.full_year_outlook - full_budget).round(2)
outlook.to_csv(cfg.RESULTS / "forecast_outlook.csv", index=False)
print("\n9+3 outlook by method\n" + outlook.to_string(index=False))
print(f"\nUsing: {best} | {len(fc):,} forecast rows")
