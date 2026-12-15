# 01_generate_data.py
# Simulates the raw files a finance team would receive for Tidewell Supply Co.,
# a fictional building-materials distributor. Nothing here is real company data.
#
# The ledger is made messy on purpose (repeated rows, mixed date formats, text amounts,
# inconsistent names, missing codes) so 02_clean_data.py has real cleaning to do.

import calendar

import numpy as np
import pandas as pd

import config as cfg

rng = np.random.default_rng(cfg.SEED)

# ---------------------------------------------------------------- budget assumptions
# FY2025 annual budget in $ thousands: cost center -> {GL account: amount}
BASE_2025 = {
    110: {6010: 1480, 6020: 355, 6220: 18, 6310: 42, 6420: 165},
    120: {6010: 1120, 6020: 269, 6030: 46, 6220: 52, 6420: 24},
    210: {6010: 310, 6020: 74, 6320: 60, 6410: 520, 6420: 36},
    220: {6010: 285, 6020: 68, 6310: 64, 6410: 390},
    310: {6010: 1360, 6020: 340, 6030: 168, 6110: 498, 6120: 144, 6220: 86},
    320: {6010: 940, 6020: 235, 6030: 112, 6110: 342, 6120: 98, 6220: 58},
    330: {6010: 890, 6020: 223, 6030: 74, 6120: 186, 6210: 780},
    410: {6010: 620, 6020: 149, 6030: 32, 6220: 12, 6310: 48},
    510: {6010: 430, 6020: 103, 6120: 66, 6310: 372},            # no Professional Services budget
    520: {6010: 395, 6020: 95, 6310: 318, 6320: 110},
    610: {6010: 540, 6020: 130, 6220: 10, 6310: 38, 6320: 145},
    620: {6010: 330, 6020: 79, 6310: 26, 6420: 8},
    710: {6010: 345, 6020: 83, 6310: 30, 6320: 42},
    720: {6010: 180, 6020: 43, 6040: 196, 6420: 14},
    810: {6010: 210, 6020: 50, 6110: 264, 6120: 118, 6220: 34},
}
BUDGET_GROWTH_2026 = {6010: 1.035, 6020: 1.045, 6030: 1.02, 6040: 1.05, 6110: 1.03, 6120: 1.03,
                      6210: 1.03, 6220: 1.02, 6310: 1.08, 6320: 1.03, 6410: 1.06, 6420: 1.02}

# Monthly shape of each account (normalized to sum to 1)
FLAT = np.ones(12)
BUILDING = np.array([.78, .80, .95, 1.06, 1.15, 1.18, 1.14, 1.12, 1.06, 1.02, .90, .84])  # construction season
SHAPE = {
    6010: FLAT,
    6020: np.array([1.14, 1.10, 1.06, 1.02, 1, .99, .98, .97, .96, .95, .92, .91]),  # payroll tax caps
    6030: BUILDING ** 1.8,
    6040: np.array([1.2, 1.2, 1.3, 1.1, 1, .9, .7, .7, 1.1, 1.1, .9, .8]),
    6110: np.array([1.10, 1.08, 1.02, .96, .94, .98, 1.04, 1.04, .98, .94, .94, .98]),
    6120: np.array([.9, .9, 1.1, 1.1, 1, 1, 1, 1, 1, 1.1, 1, .9]),
    6210: BUILDING,
    6220: BUILDING ** .5,
    6310: FLAT,
    6320: np.array([1.5, 1.6, 1.4, .8, .7, .8, .7, .7, .8, .9, .9, 1.2]),            # audit season
    6410: np.array([.4, .6, 1.5, 1.8, 1.6, 1.1, .7, .7, 1.2, 1.1, .8, .5]),
    6420: np.array([.8, 1.1, 1.2, 1.1, 1, .9, .7, .8, 1.2, 1.2, 1.1, .9]),
}
SHAPE = {k: np.array(v) / np.sum(v) for k, v in SHAPE.items()}

# Month-to-month noise in actual spending (standard deviation as a share of budget)
NOISE = {6010: .012, 6020: .015, 6030: .09, 6040: .12, 6110: .025, 6120: .11,
         6210: .05, 6220: .07, 6310: .03, 6320: .12, 6410: .09, 6420: .12}

# How actuals drift from budget: (year, cost center, account, first month, last month, multiplier)
EVENTS = [
    # FY2025, a fairly normal year
    (2025, 330, 6210, 6, 12, 1.05),
    (2025, 720, 6040, 1, 12, 0.93),
    (2025, 510, 6310, 7, 12, 1.06),
    # FY2026
    (2026, 330, 6210, 3, 4, 1.09), (2026, 330, 6210, 5, 12, 1.21),    # diesel and outside freight
    (2026, 310, 6010, 2, 12, 0.935), (2026, 310, 6020, 2, 12, 0.94),  # open warehouse jobs...
    (2026, 310, 6030, 2, 12, 1.62),                                   # ...covered by overtime and temps
    (2026, 320, 6030, 4, 12, 1.22),
    (2026, 510, 6310, 4, 12, 1.24),                                   # cloud usage after a migration
    (2026, 210, 6410, 3, 5, 0.62), (2026, 210, 6410, 8, 9, 1.38),     # campaign slipped from spring to fall
    (2026, 220, 6410, 1, 12, 0.96),
    (2026, 720, 6040, 1, 12, 0.78),                                   # training delayed
    (2026, 110, 6420, 4, 12, 0.88),
    (2026, 410, 6010, 5, 12, 0.96),
    (2026, 810, 6120, 7, 8, 1.55),                                    # HVAC failure
]
# Spending with no budget at all: (year, month, cost center, account, vendor, amount)
UNBUDGETED = [
    (2026, 5, 510, 6320, "Ironbark Cyber Response", 48_600.00),
    (2026, 6, 510, 6320, "Ironbark Cyber Response", 37_250.00),
    (2026, 7, 510, 6320, "Ironbark Cyber Response", 11_900.00),
]
# Credits posted to the ledger as negative amounts
CREDITS = [
    (2026, 2, 220, 6410, "Larkspur Media", -9_800.00),
    (2026, 4, 520, 6320, "Cobalt Systems Group", -14_750.00),         # bigger than that month's spend
    (2026, 8, 310, 6120, "Millrace Equipment", -6_420.00),
    (2025, 10, 610, 6320, "Fenwick Hale Advisors", -7_300.00),
]

VENDORS = {
    6010: ["Payroll"], 6020: ["Payroll Taxes", "Meridian Benefits"],
    6030: ["Payroll Overtime", "Quickstaff Temps", "Harbor Labor Pool"],
    6040: ["TalentBridge", "SkillForge Training", "Job Board Ads"],
    6110: ["Property Lease", "Tri-County Power", "Bay Water & Gas"],
    6120: ["Millrace Equipment", "Forklift Service Co", "Summit HVAC"],
    6210: ["Fuel Card Program", "Overland Freight", "Bluepoint Carriers"],
    6220: ["OfficeWorks Supply", "PackRight Materials"],
    6310: ["Nimbus Cloud", "LedgerSuite ERP", "Seatwise Licenses"],
    6320: ["Fenwick Hale Advisors", "Cobalt Systems Group"],
    6410: ["Larkspur Media", "Adline Digital", "Tradeshow Partners"],
    6420: ["Corporate Card", "Roadway Hotels"],
}
ENTRIES = {6010: 2, 6020: 2, 6030: 8, 6040: 5, 6110: 4, 6120: 7, 6210: 22,
           6220: 8, 6310: 5, 6320: 3, 6410: 10, 6420: 14}        # ledger entries per month

# ---------------------------------------------------------------- budget
rows = []
for year in (2025, 2026):
    for cc, accounts in BASE_2025.items():
        for acct, annual_k in accounts.items():
            annual = annual_k * 1000 * (BUDGET_GROWTH_2026[acct] if year == 2026 else 1)
            # budgets are set to the nearest $100
            for m, amt in enumerate(np.round(annual * SHAPE[acct], -2), start=1):
                rows.append((year, m, cc, acct, amt))
budget = pd.DataFrame(rows, columns=["fiscal_year", "month", "cost_center", "gl_account", "budget_amount"])

# ---------------------------------------------------------------- ledger
multiplier = {}
for y, cc, acct, m1, m2, k in EVENTS:
    for m in range(m1, m2 + 1):
        multiplier[(y, m, cc, acct)] = k


def ledger_row(y, m, cc, acct, vendor, amt):
    day = int(rng.integers(1, calendar.monthrange(y, m)[1] + 1))
    return [pd.Timestamp(y, m, day), cc, acct, vendor, round(float(amt), 2)]


ledger = []
for b in budget.itertuples():
    y, m = b.fiscal_year, b.month
    if (y, m) > (cfg.AS_OF_YEAR, cfg.AS_OF_MONTH):
        continue                                           # months that haven't closed yet
    total = b.budget_amount * multiplier.get((y, m, b.cost_center, b.gl_account), 1)
    total *= 1 + rng.normal(0, NOISE[b.gl_account])
    shares = rng.dirichlet(np.full(ENTRIES[b.gl_account], 6.0))
    for s in shares:
        ledger.append(ledger_row(y, m, b.cost_center, b.gl_account, rng.choice(VENDORS[b.gl_account]), total * s))
for y, m, cc, acct, vendor, amt in UNBUDGETED + CREDITS:
    ledger.append(ledger_row(y, m, cc, acct, vendor, amt))

ledger = pd.DataFrame(ledger, columns=["post_date", "cost_center", "gl_account", "vendor", "amount"])
ledger = ledger.sort_values("post_date", kind="stable").reset_index(drop=True)
ledger.insert(0, "entry_id", [f"JE{i:06d}" for i in range(1, len(ledger) + 1)])

# ---------------------------------------------------------------- revenue ($ thousands per year)
REV_2025 = {"Contractor": 39_800, "Retail Counter": 14_600, "Online": 5_900}
REV_GROWTH = {"Contractor": 1.05, "Retail Counter": 1.02, "Online": 1.18}
REV_ACTUAL = {2025: {"Contractor": 1.004, "Retail Counter": .992, "Online": 1.03},
              2026: {"Contractor": 1.021, "Retail Counter": .957, "Online": 1.058}}
shape = BUILDING / BUILDING.sum()
rows = []
for year in (2025, 2026):
    for ch in cfg.CHANNELS:
        annual = REV_2025[ch] * 1000 * (REV_GROWTH[ch] if year == 2026 else 1)
        for m in range(1, 13):
            bud = round(annual * shape[m - 1], -3)
            closed = (year, m) <= (cfg.AS_OF_YEAR, cfg.AS_OF_MONTH)
            act = round(bud * REV_ACTUAL[year][ch] * (1 + rng.normal(0, .022)), 2) if closed else np.nan
            rows.append((year, m, ch, bud, act))
revenue = pd.DataFrame(rows, columns=["fiscal_year", "month", "channel", "budget_revenue", "actual_revenue"])

# ---------------------------------------------------------------- make the ledger messy
raw = ledger.copy()
raw["account_name"] = raw.gl_account.map(lambda a: cfg.ACCOUNTS[a][0])
raw["department"] = raw.cost_center.map(lambda c: cfg.COST_CENTERS[c][1])
raw = raw.astype({"cost_center": object, "gl_account": object, "amount": object, "post_date": object})
n = len(raw)


def pick(share):
    return rng.choice(n, size=int(n * share), replace=False)


dates = pd.to_datetime(ledger.post_date)
raw["post_date"] = dates.dt.strftime("%Y-%m-%d")
us = pick(.12)
raw.loc[us, "post_date"] = dates.iloc[us].dt.strftime("%m/%d/%Y")
i = pick(.10)
raw.loc[i, "amount"] = [f"${a:,.2f}" if a >= 0 else f"(${-a:,.2f})" for a in ledger.amount.iloc[i]]
i = pick(.05)
raw.loc[i, "department"] = raw.department.iloc[i].str.upper()
i = pick(.04)
raw.loc[i, "department"] = " " + raw.department.iloc[i] + " "
it = raw.index[raw.department == "Information Technology"]
raw.loc[rng.choice(it, len(it) // 5, replace=False), "department"] = "IT"
i = pick(.04)
raw.loc[i, "account_name"] = raw.account_name.iloc[i].str.replace("&", "and")
raw.loc[pick(.015), "gl_account"] = ""                     # code missing, name still there
raw.loc[pick(.01), "department"] = ""                      # department missing, cost center still there
raw = pd.concat([raw, raw.iloc[rng.choice(n, 58, replace=False)]])           # the same entries exported twice
raw = raw.sort_values("entry_id", kind="stable")

cfg.RAW.mkdir(parents=True, exist_ok=True)
raw[["entry_id", "post_date", "department", "cost_center", "gl_account", "account_name", "vendor", "amount"]] \
    .to_csv(cfg.RAW / "gl_export.csv", index=False)
budget.to_csv(cfg.RAW / "budget.csv", index=False, float_format="%.0f")
revenue.to_csv(cfg.RAW / "revenue.csv", index=False)
# The answer key: what the ledger looked like before the mess. Only the tests read it.
ledger.assign(period=dates.dt.strftime("%Y-%m")).groupby(["period", "cost_center", "gl_account"]).amount.sum() \
    .round(2).reset_index().to_csv(cfg.ROOT / "tests" / "answer_key.csv", index=False)

print(f"Raw ledger: {len(raw):,} rows | budget: {len(budget):,} rows | revenue: {len(revenue)} rows")
