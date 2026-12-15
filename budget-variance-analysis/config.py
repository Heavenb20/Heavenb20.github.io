# config.py
# Shared settings for every script: folders, the reporting date, and the company's structure.

from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
RESULTS = ROOT / "results"
CHARTS = ROOT / "charts"
WORKBOOK = ROOT / "excel" / "budget_variance_workbook.xlsx"

SEED = 2026
AS_OF_YEAR = 2026
AS_OF_MONTH = 9                       # September 2026 is the last closed month
MATERIAL_DOLLARS = 25_000             # a line is flagged only if it passes BOTH tests
MATERIAL_PCT = 0.05

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# cost center code: (name, department)
COST_CENTERS = {
    110: ("Contractor Sales", "Sales"),
    120: ("Retail Counters", "Sales"),
    210: ("Brand & Advertising", "Marketing"),
    220: ("Digital Marketing", "Marketing"),
    310: ("Baltimore Warehouse", "Operations"),
    320: ("Richmond Warehouse", "Operations"),
    330: ("Fleet & Delivery", "Operations"),
    410: ("Customer Service", "Customer Service"),
    510: ("IT Infrastructure", "Information Technology"),
    520: ("Business Applications", "Information Technology"),
    610: ("Accounting", "Finance"),
    620: ("FP&A", "Finance"),
    710: ("HR Operations", "Human Resources"),
    720: ("Recruiting & Training", "Human Resources"),
    810: ("Facilities", "Facilities"),
}

# GL account: (expense category, category group)
ACCOUNTS = {
    6010: ("Salaries & Wages", "People"),
    6020: ("Benefits & Payroll Taxes", "People"),
    6030: ("Overtime & Temp Labor", "People"),
    6040: ("Recruiting & Training", "People"),
    6110: ("Rent & Utilities", "Facilities & Equipment"),
    6120: ("Equipment & Maintenance", "Facilities & Equipment"),
    6210: ("Fuel & Freight", "Operating"),
    6220: ("Supplies", "Operating"),
    6310: ("Software & Cloud", "Technology & Services"),
    6320: ("Professional Services", "Technology & Services"),
    6410: ("Advertising & Promotion", "Sales & Marketing"),
    6420: ("Travel & Meals", "Sales & Marketing"),
}

CHANNELS = ["Contractor", "Retail Counter", "Online"]
