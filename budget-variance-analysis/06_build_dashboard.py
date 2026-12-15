# 06_build_dashboard.py
# Packs the clean data into dashboard/data.js for the web dashboard, and draws the README charts.

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import config as cfg

v = pd.read_csv(cfg.CLEAN / "budget_vs_actual.csv", parse_dates=["month_start"])
fc = pd.read_csv(cfg.CLEAN / "fact_forecast.csv", parse_dates=["month_start"])
rev = pd.read_csv(cfg.CLEAN / "fact_revenue.csv", parse_dates=["month_start"])
outlook = pd.read_csv(cfg.RESULTS / "forecast_outlook.csv")
DEPTS = list(dict.fromkeys(d for _, d in cfg.COST_CENTERS.values()))
CATS = [c for c, _ in cfg.ACCOUNTS.values()]

# ---------------------------------------------------------------- web dashboard data
# One compact row per cost center, category, and month:
# [year, month, cost center, category index, budget, actual or null, 9+3 forecast or null, 6+6 forecast or null]
wide = fc.pivot_table(index=["month_start", "cost_center", "gl_account"], columns="version", values="forecast_amount").reset_index() \
    .rename(columns={"9+3": "latest", "6+6": "june"})
d = v.merge(wide[["month_start", "cost_center", "gl_account", "latest", "june"]], how="left")


def num(x, digits=2):
    return None if pd.isna(x) else round(float(x), digits)


rows = [[int(r.fiscal_year), int(r.month), int(r.cost_center), CATS.index(r.category), num(r.budget_amount), num(r.actual_amount),
         num(r.latest), num(r.june)] for r in d.itertuples(index=False)]
rev_rows = [[r.month_start.year, r.month_start.month, r.channel, num(r.budget_revenue), num(r.actual_revenue)] for r in rev.itertuples()]
payload = {
    "asOf": [cfg.AS_OF_YEAR, cfg.AS_OF_MONTH], "minDollars": cfg.MATERIAL_DOLLARS, "minPct": cfg.MATERIAL_PCT,
    "months": cfg.MONTHS, "departments": DEPTS, "categories": CATS,
    "costCenters": {c: {"name": n, "dept": dd} for c, (n, dd) in cfg.COST_CENTERS.items()}, "rows": rows, "revenue": rev_rows,
}
(cfg.ROOT / "dashboard" / "data.js").write_text("window.BVA=" + json.dumps(payload, separators=(",", ":")) + ";\n")

# ---------------------------------------------------------------- README charts
BLUE, GRAY, LIGHT, INK, MUTED = "#257DE0", "#B8BCC6", "#9DC8F7", "#1D1C24", "#5A5963"
plt.rcParams.update({
    "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": INK,
    "axes.edgecolor": "#E3E1DC", "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "grid.color": "#ECEAE5", "axes.axisbelow": True, "xtick.major.size": 0, "ytick.major.size": 0, "savefig.dpi": 160})
cfg.CHARTS.mkdir(exist_ok=True)
now = v[(v.fiscal_year == cfg.AS_OF_YEAR) & (v.month <= cfg.AS_OF_MONTH)]


def titles(fig, title, subtitle):
    fig.text(0.03, 0.95, title, fontsize=15, fontweight="bold", va="top")
    fig.text(0.03, 0.885, subtitle, fontsize=10.5, color=MUTED, va="top")


def money(x):
    return f"{'-' if x < 0 else '+'}${abs(x) / 1000:,.0f}K"


def hbar(ax, s, highlight):
    s = s.sort_values()
    ax.barh(s.index, s, color=[BLUE if i in highlight else GRAY for i in s.index], height=0.62)
    pad = s.abs().max() * 0.02
    for i, x in enumerate(s):
        ax.text(x + (pad if x >= 0 else -pad), i, money(x), va="center", ha="left" if x >= 0 else "right", fontsize=10)
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.grid(False)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    ax.set_xlim(s.min() * 1.35, s.max() * 1.2)


# 1. Variance % by month
m = now.groupby("month")[["budget_amount", "actual_amount"]].sum()
pct = (m.actual_amount / m.budget_amount - 1) * 100
fig, ax = plt.subplots(figsize=(9, 5))
fig.subplots_adjust(left=0.08, right=0.96, top=0.78, bottom=0.1)
ax.bar(cfg.MONTHS[:cfg.AS_OF_MONTH], pct, color=[BLUE if x > 0 else GRAY for x in pct], width=0.6)
for i, x in enumerate(pct):
    ax.text(i, x + (0.12 if x >= 0 else -0.12), f"{x + 0.0:+.1f}%".replace("-0.0%", "0.0%"), ha="center", va="bottom" if x >= 0 else "top", fontsize=10)
ax.axhline(0, color=MUTED, lw=0.8)
ax.grid(axis="x", visible=False)
ax.set_ylabel("Actual vs. budget (%)")
ax.set_ylim(pct.min() - 0.9, pct.max() + 0.9)
titles(fig, "Under budget through April, over budget every month since",
       "Operating expenses vs. budget by month, January to September 2026")
fig.savefig(cfg.CHARTS / "01_variance_by_month.png")

# 2. Variance by category
cat = now.groupby("category")[["budget_amount", "actual_amount"]].sum()
cv = cat.actual_amount - cat.budget_amount
fig, ax = plt.subplots(figsize=(9, 5.6))
fig.subplots_adjust(left=0.27, right=0.96, top=0.8, bottom=0.04)
hbar(ax, cv, list(cv.nlargest(3).index))
titles(fig, "Three categories drive most of the overspending", "Actual minus budget by expense category, January to September 2026")
fig.savefig(cfg.CHARTS / "02_variance_by_category.png")

# 3. Baltimore warehouse: overtime vs. open jobs
wh = now[now.cost_center == 310].groupby("category")[["budget_amount", "actual_amount"]].sum()
wv = wh.actual_amount - wh.budget_amount
parts = pd.Series({"Overtime & temps": wv["Overtime & Temp Labor"], "Salaries": wv["Salaries & Wages"], "Benefits": wv["Benefits & Payroll Taxes"]})
parts["Net labor cost"] = parts.sum()
fig, ax = plt.subplots(figsize=(9, 4.2))
fig.subplots_adjust(left=0.2, right=0.96, top=0.74, bottom=0.05)
s = parts[::-1]
ax.barh(s.index, s, color=[INK if i == "Net labor cost" else BLUE if x > 0 else GRAY for i, x in s.items()], height=0.6)
for i, x in enumerate(s):
    ax.text(x + (1200 if x >= 0 else -1200), i, money(x), va="center", ha="left" if x >= 0 else "right", fontsize=10)
ax.axvline(0, color=MUTED, lw=0.8)
ax.grid(False)
ax.set_xticks([])
ax.spines["bottom"].set_visible(False)
ax.set_xlim(s.min() * 1.3, s.max() * 1.2)
titles(fig, "Overtime is covering open jobs, so labor is close to budget", "Baltimore Warehouse labor, actual minus budget, January to September 2026")
fig.savefig(cfg.CHARTS / "03_warehouse_labor.png")

# 4. Outlook by method
o = outlook.set_index("method").variance_to_budget.sort_values()
fig, ax = plt.subplots(figsize=(9, 4.2))
fig.subplots_adjust(left=0.27, right=0.96, top=0.74, bottom=0.05)
hbar(ax, o, list(outlook[outlook.used].method))
ax.set_xlim(0, o.max() * 1.15)
titles(fig, "Every method says the year ends over budget", "Projected full-year variance by forecast method. Blue is the one I used.")
fig.savefig(cfg.CHARTS / "04_outlook_by_method.png")
print(f"dashboard/data.js: {len(rows):,} rows | 4 charts")
