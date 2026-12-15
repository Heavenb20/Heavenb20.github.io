# tests/test_project.py
# Checks the project from the outside. Totals are recalculated straight from the raw files with
# plain Python (csv + Decimal), not with the project's own pandas code, then compared with the
# clean data, the Excel workbook, the Power BI project, and the web dashboard.
#
# Run from the project folder:  python -m pytest tests -v

import csv
import json
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import config as cfg  # noqa: E402

CENT = Decimal("0.01")
SOFFICE = shutil.which("soffice")


# ================================================================ independent recalculation
def raw_rows(name):
    with open(cfg.RAW / name, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_amount(text):
    value = Decimal(re.sub(r"[$,()]", "", text))
    return -value if text.startswith("(") else value


@pytest.fixture(scope="module")
def actual():
    """{(year, month, cost center, account): Decimal} built directly from the messy export."""
    by_name = {n: code for code, (n, _) in cfg.ACCOUNTS.items()}
    seen, out = set(), defaultdict(Decimal)
    for r in raw_rows("gl_export.csv"):
        if r["entry_id"] in seen:
            continue
        seen.add(r["entry_id"])
        d = datetime.strptime(r["post_date"], "%m/%d/%Y" if "/" in r["post_date"] else "%Y-%m-%d")
        acct = int(r["gl_account"]) if r["gl_account"] else by_name[r["account_name"].replace(" and ", " & ")]
        out[(d.year, d.month, int(r["cost_center"]), acct)] += parse_amount(r["amount"])
    return out


@pytest.fixture(scope="module")
def budget():
    return {(int(r["fiscal_year"]), int(r["month"]), int(r["cost_center"]), int(r["gl_account"])): Decimal(r["budget_amount"])
            for r in raw_rows("budget.csv")}


def add(data, year, m1, m2, dept=None, cat=None, cc=None):
    return sum((v for (y, m, c, a), v in data.items() if y == year and m1 <= m <= m2
                and (dept is None or cfg.COST_CENTERS[c][1] == dept) and (cat is None or cfg.ACCOUNTS[a][0] == cat)
                and (cc is None or c == cc)), Decimal(0))


DEPTS = list(dict.fromkeys(d for _, d in cfg.COST_CENTERS.values()))
CATS = [c for c, _ in cfg.ACCOUNTS.values()]


def close(a, b, tol=0.01):
    return abs(float(a) - float(b)) <= tol


# ================================================================ data
def test_clean_ledger_matches_answer_key():
    """The generator saved the ledger's true totals before making it messy. Cleaning must get back to them."""
    key = pd.read_csv(ROOT / "tests" / "answer_key.csv")
    gl = pd.read_csv(cfg.CLEAN / "fact_actuals.csv")
    got = gl.assign(period=gl.month_start.str[:7]).groupby(["period", "cost_center", "gl_account"]).amount.sum().round(2).reset_index()
    m = key.merge(got, on=["period", "cost_center", "gl_account"], how="outer", suffixes=("_key", "_got"))
    assert m.notna().all().all()
    assert (m.amount_key - m.amount_got).abs().max() < 0.005


def test_clean_ledger_matches_independent_total(actual):
    gl = pd.read_csv(cfg.CLEAN / "fact_actuals.csv")
    assert close(gl.amount.sum(), sum(actual.values()))
    assert gl.entry_id.is_unique and gl.notna().all().all()


def test_raw_file_really_is_messy():
    """Guards against a cleaning step that 'passes' because there was nothing to clean."""
    rows = raw_rows("gl_export.csv")
    assert len(rows) > len({r["entry_id"] for r in rows})
    assert any("/" in r["post_date"] for r in rows) and any("$" in r["amount"] for r in rows)
    assert any(r["amount"].startswith("($") or r["amount"].startswith("-") for r in rows)
    assert any(r["gl_account"] == "" for r in rows) and any(r["department"] == "" for r in rows)


def test_no_duplicate_keys_or_orphans():
    v = pd.read_csv(cfg.CLEAN / "budget_vs_actual.csv")
    assert not v.duplicated(["month_start", "cost_center", "gl_account"]).any()
    cc, ac, dates = (pd.read_csv(cfg.CLEAN / f) for f in ("dim_cost_center.csv", "dim_account.csv", "dim_date.csv"))
    assert cc.cost_center.is_unique and ac.gl_account.is_unique and dates.date.is_unique
    assert len(dates) == 730
    for f in ("fact_actuals", "fact_budget", "fact_forecast"):
        t = pd.read_csv(cfg.CLEAN / f"{f}.csv")
        assert t.cost_center.isin(cc.cost_center).all() and t.gl_account.isin(ac.gl_account).all()
        assert t.month_start.isin(dates.date).all()


def test_open_months_are_blank_not_zero():
    v = pd.read_csv(cfg.CLEAN / "budget_vs_actual.csv")
    is_open = (v.fiscal_year == cfg.AS_OF_YEAR) & (v.month > cfg.AS_OF_MONTH)
    assert v[is_open].actual_amount.isna().all() and v[~is_open].actual_amount.notna().all()


def test_edge_cases_exist_in_the_data(actual, budget):
    """Zero-budget spending and a month with a net credit are both in the dataset, so the checks below exercise them."""
    assert any(v != 0 and budget.get(k, 0) == 0 for k, v in actual.items())
    assert any(v < 0 for v in actual.values())


# ================================================================ forecast
def test_forecast_recalculated(actual, budget):
    """Rebuild every forecast row: remaining budget x (actual to date / budget to date)."""
    fc = pd.read_csv(cfg.CLEAN / "fact_forecast.csv")
    for r in fc.itertuples():
        cut, m = int(r.version.split("+")[0]), int(r.month_start[5:7])
        b = sum(budget.get((2026, i, r.cost_center, r.gl_account), Decimal(0)) for i in range(1, cut + 1))
        a = sum(actual.get((2026, i, r.cost_center, r.gl_account), Decimal(0)) for i in range(1, cut + 1))
        want = budget.get((2026, m, r.cost_center, r.gl_account), Decimal(0)) * (a / b) if b else 0
        assert close(r.forecast_amount, want, 0.011), r


def test_forecast_uses_no_future_data():
    fc = pd.read_csv(cfg.CLEAN / "fact_forecast.csv")
    assert (fc.month_start.str[5:7].astype(int) > fc.version.str.split("+").str[0].astype(int)).all()


# ================================================================ Excel workbook
def recalc(tmp, **settings):
    """Change the Settings (or Explorer) cells, recalculate in LibreOffice, and return the values."""
    wb = load_workbook(cfg.WORKBOOK)
    for ref, val in settings.items():
        sheet, cell = ("Explorer", ref[2:]) if ref.startswith("X_") else ("Settings", ref)
        wb[sheet][cell] = val
    src = tmp / "t.xlsx"
    wb.save(src)
    out = tmp / "out"
    subprocess.run([SOFFICE, "--headless", "--convert-to", "xlsx", "--outdir", str(out), str(src)], check=True, capture_output=True)
    return load_workbook(out / "t.xlsx", data_only=True)


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    """The workbook's values. A freshly built file has none until a spreadsheet app opens it, so recalculate if needed."""
    wb = load_workbook(cfg.WORKBOOK, data_only=True)
    if wb["Summary"]["B5"].value is None:
        if not SOFFICE:
            pytest.skip("Open the workbook in Excel and save it once, or install LibreOffice")
        wb = recalc(tmp_path_factory.mktemp("saved"))
    return wb


def errors_in(wb):
    return [f"{ws.title}!{c.coordinate}={c.value}" for ws in wb for row in ws.iter_rows() for c in row
            if isinstance(c.value, str) and c.value.startswith("#")]


def check_workbook(wb, actual, budget, year, m):
    """Every department, category, month, and quarter in the workbook against the raw-file recalculation."""
    assert errors_in(wb) == []
    for ws, names, kw, first in ((wb["Departments"], DEPTS, "dept", 5), (wb["Categories"], CATS, "cat", 5)):
        found = {ws.cell(r, 2).value: r for r in range(first, 40) if ws.cell(r, 2).value in names and ws.cell(r, 4).value is not None}
        # Customer Service and Facilities are both a department and a cost center; the first match is the department
        for n in names:
            rows = [r for r in range(first, 40) if ws.cell(r, 2).value == n]
            r = rows[0] if rows else found[n]
            b, a = add(budget, year, 1, m, **{kw: n}), add(actual, year, 1, m, **{kw: n})
            assert close(ws.cell(r, 3).value, b) and close(ws.cell(r, 4).value, a) and close(ws.cell(r, 5).value, a - b), n
            if b:
                assert close(ws.cell(r, 6).value, (a - b) / b, 1e-9), n
    ws = wb["Departments"]
    for cc, (name, _) in cfg.COST_CENTERS.items():
        r = next(r for r in range(5, 40) if ws.cell(r, 2).value == f"{cc}  {name}")
        b, a = add(budget, year, 1, m, cc=cc), add(actual, year, 1, m, cc=cc)
        assert close(ws.cell(r, 3).value, b) and close(ws.cell(r, 4).value, a) and close(ws.cell(r, 8).value, add(budget, year, 1, 12, cc=cc)), name
    # Forecast with the year-to-date method, line by line
    want = defaultdict(Decimal)
    for cc, acct in {(c, a) for (_, _, c, a) in budget}:
        cat = cfg.ACCOUNTS[acct][0]
        b, a = add(budget, year, 1, m, cc=cc, cat=cat), add(actual, year, 1, m, cc=cc, cat=cat)
        want[cfg.COST_CENTERS[cc][1]] += add(budget, year, m + 1, 12, cc=cc, cat=cat) * (a / b) if b else 0
    for i, dept in enumerate(DEPTS, start=5):
        assert wb["Forecast"].cell(i, 2).value == dept and close(wb["Forecast"].cell(i, 4).value, want[dept]), f"{dept} forecast"
    mo = wb["Monthly"]
    for i in range(1, 13):
        assert close(mo.cell(i + 4, 3).value, add(budget, year, i, i))
        if i <= m:
            assert close(mo.cell(i + 4, 4).value, add(actual, year, i, i))
        else:
            assert mo.cell(i + 4, 4).value in (None, "")
    for q in range(4):
        lo, hi = q * 3 + 1, min(q * 3 + 3, m)
        assert close(mo.cell(22 + q, 3).value, add(budget, year, lo, hi)) and close(mo.cell(22 + q, 4).value, add(actual, year, lo, hi))
    assert wb["Checks"]["F21"].value == "ALL OK"


def test_workbook_as_saved(saved, actual, budget):
    check_workbook(saved, actual, budget, 2026, 9)
    assert saved["Summary"]["J8"].value == "ALL OK"


def test_workbook_calculates_instead_of_hardcoding():
    wb = load_workbook(cfg.WORKBOOK)
    for name in ("Summary", "Monthly", "Departments", "Categories", "Revenue", "Line Items", "Explorer"):
        typed = [c.coordinate for row in wb[name].iter_rows() for c in row if isinstance(c.value, (int, float)) and abs(c.value) > 9999]
        assert typed == [], f"{name}: {typed}"


def test_zero_budget_line_says_na_not_error(saved, actual):
    ws = saved["Line Items"]
    row = next(r for r in range(6, 90) if ws.cell(r, 3).value == 510 and ws.cell(r, 5).value == 6320)
    assert ws.cell(row, 7).value == 0 and ws.cell(row, 10).value == "n/a" and ws.cell(row, 11).value == "Over: no budget"
    assert close(ws.cell(row, 8).value, add(actual, 2026, 1, 9, cat="Professional Services", cc=510))


def test_flags_need_both_thresholds(saved):
    ws = saved["Line Items"]
    for r in range(6, 6 + 72):
        if ws.cell(r, 2).value in (None, "Total"):
            break
        b, a, flag = ws.cell(r, 7).value, ws.cell(r, 8).value, ws.cell(r, 11).value
        big = abs(a - b) >= cfg.MATERIAL_DOLLARS and (b == 0 or abs(a - b) / b >= cfg.MATERIAL_PCT)
        assert flag == (("Over: no budget" if b == 0 else "Over" if a > b else "Under") if big else "On track")


def test_workbook_forecast_matches_python(saved):
    wb = saved
    fc, out = pd.read_csv(cfg.CLEAN / "fact_forecast.csv"), pd.read_csv(cfg.RESULTS / "forecast_outlook.csv").set_index("method")
    ws = wb["Forecast"]
    assert close(ws["D13"].value, fc[fc.version == "9+3"].forecast_amount.sum(), 2)
    prior = fc[(fc.version == "6+6") & (fc.month_start < "2026-10-01")].forecast_amount.sum()
    assert close(ws["C36"].value, prior, 2)
    for r in range(19, 23):
        assert close(ws.cell(r, 4).value, out.loc[ws.cell(r, 2).value, "full_year_outlook"], 2)


@pytest.mark.skipif(not SOFFICE, reason="needs LibreOffice")
@pytest.mark.parametrize("year,month", [(2026, 1), (2026, 3), (2026, 4), (2026, 6), (2025, 12), (2025, 7)])
def test_workbook_after_changing_the_period(tmp_path, actual, budget, year, month):
    check_workbook(recalc(tmp_path, C5=year, C6=month), actual, budget, year, month)


@pytest.mark.skipif(not SOFFICE, reason="needs LibreOffice")
@pytest.mark.parametrize("method", ["Last 3 months vs. budget", "Budget as is", "Average month so far"])
def test_workbook_after_changing_the_forecast_method(tmp_path, method):
    wb = recalc(tmp_path, C7=method)
    out = pd.read_csv(cfg.RESULTS / "forecast_outlook.csv").set_index("method")
    assert errors_in(wb) == [] and wb["Checks"]["F21"].value == "ALL OK"
    assert close(wb["Forecast"]["F13"].value, out.loc[method, "full_year_outlook"], 2)


@pytest.mark.skipif(not SOFFICE, reason="needs LibreOffice")
@pytest.mark.parametrize("year,dept,cat,q", [(2026, "Operations", "Fuel & Freight", "All"), (2025, "All", "All", "Q4"),
                                             (2026, "Information Technology", "Professional Services", "Q2"), (2026, "Finance", "Fuel & Freight", "All"),
                                             (2026, "All", "All", "Q4")])
def test_explorer_filters(tmp_path, actual, budget, year, dept, cat, q):
    """Includes a selection with no data at all (Finance has no fuel) and a quarter that hasn't closed."""
    wb = recalc(tmp_path, X_C4=year, X_C5=dept, X_C6=cat, X_C7=q)
    lo, hi = (1, 12) if q == "All" else (int(q[1]) * 3 - 2, int(q[1]) * 3)
    hi = min(hi, 9 if year == 2026 else 12)
    kw = {"dept": None if dept == "All" else dept, "cat": None if cat == "All" else cat}
    assert errors_in(wb) == []
    assert close(wb["Explorer"]["G4"].value, add(budget, year, lo, hi, **kw)) and close(wb["Explorer"]["G5"].value, add(actual, year, lo, hi, **kw))


def test_revenue(saved):
    ws = saved["Revenue"]
    rows = [r for r in raw_rows("revenue.csv") if r["fiscal_year"] == "2026" and int(r["month"]) <= 9]
    for i, ch in enumerate(cfg.CHANNELS, start=5):
        mine = [r for r in rows if r["channel"] == ch]
        assert close(ws.cell(i, 3).value, sum(float(r["budget_revenue"]) for r in mine))
        assert close(ws.cell(i, 4).value, sum(float(r["actual_revenue"]) for r in mine))


# ================================================================ Power BI project
PBI = ROOT / "powerbi"


def test_powerbi_columns_exist_in_the_csv_files():
    for f in (PBI / "budget_variance.SemanticModel/definition/tables").glob("*.tmdl"):
        if f.stem == "Metrics":
            continue
        text = f.read_text()
        header = next(csv.reader(open(cfg.CLEAN / f"{f.stem}.csv")))
        assert re.findall(r"sourceColumn: (\w+)", text) == header, f.stem


def test_powerbi_visuals_only_use_fields_that_exist():
    fields = {}
    for f in (PBI / "budget_variance.SemanticModel/definition/tables").glob("*.tmdl"):
        t = f.read_text()
        fields[f.stem] = set(re.findall(r"^\tcolumn (\w+)", t, re.M)) | set(re.findall(r"^\tmeasure '([^']+)'", t, re.M))

    def walk(o):
        if isinstance(o, dict):
            if "Property" in o and "Entity" in o.get("Expression", {}).get("SourceRef", {}):
                yield o["Expression"]["SourceRef"]["Entity"], o["Property"]
            for x in o.values():
                yield from walk(x)
        elif isinstance(o, list):
            for x in o:
                yield from walk(x)
    visuals = list((PBI / "budget_variance.Report").rglob("visual.json"))
    used = {u for f in visuals for u in walk(json.loads(f.read_text()))}
    assert len(visuals) == 40 and used
    assert [u for u in used if u[1] not in fields[u[0]]] == []


def test_dax_only_references_things_that_exist():
    tables = {f.stem: f.read_text() for f in (PBI / "budget_variance.SemanticModel/definition/tables").glob("*.tmdl")}
    measures = set(re.findall(r"^\tmeasure '([^']+)'", tables["Metrics"], re.M))
    doc = (PBI / "DAX_MEASURES.md").read_text()
    for table, column in re.findall(r"(\w+)\[(\w+)\]", doc):
        assert re.search(rf"^\tcolumn {column}$", tables[table], re.M), f"{table}[{column}]"
    for m in re.findall(r"(?<![\w])\[([^\]]+)\]", re.sub(r"\w+\[\w+\]", "", "\n".join(re.findall(r"```dax(.*?)```", doc, re.S)))):
        assert m in measures, m


# ================================================================ web dashboard
def test_web_dashboard_matches_raw_totals(actual, budget):
    """Load the page in a real browser, set filters, and read the numbers off the screen."""
    sync_api = pytest.importorskip("playwright.sync_api")

    def usd(x):
        n = int(Decimal(x).quantize(Decimal(1), rounding="ROUND_HALF_UP"))
        return f"${n:,}"
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto((ROOT / "dashboard" / "index.html").as_uri())
        for year, dept, cat, (lo, hi) in [("2026", "", "", (1, 9)), ("2026", "Operations", "", (1, 9)), ("2025", "", "", (1, 12)),
                                          ("2026", "Information Technology", "Professional Services", (1, 9)), ("2026", "Finance", "Fuel & Freight", (1, 9))]:
            page.select_option("#f-year", year)
            page.select_option("#f-dept", dept)
            page.select_option("#f-cat", str(CATS.index(cat)) if cat else "")
            kw = {"dept": dept or None, "cat": cat or None}
            b, a = add(budget, int(year), lo, hi, **kw), add(actual, int(year), lo, hi, **kw)
            assert page.inner_text("#k-budget") == usd(b)
            assert page.inner_text("#k-actual") == usd(a)
            assert page.inner_text("#k-var") == usd(abs(a - b))
            assert "NaN" not in page.inner_text("body") and "Infinity" not in page.inner_text("body")
        page.click("button[type=reset]")
        page.wait_for_timeout(100)
        assert page.inner_text("#k-outlook-note").endswith("over") and page.locator("#lines tbody tr").count() == 8
        for q in ("Q4",):
            page.select_option("#f-quarter", q)
            assert "no closed months" in page.inner_text("#k-var-note")
        browser.close()
        assert problems == []


# ================================================================ written claims
def test_readme_numbers(actual, budget):
    """The headline numbers in the README have to match the data."""
    text = (ROOT / "README.md").read_text()
    b, a = add(budget, 2026, 1, 9), add(actual, 2026, 1, 9)

    def v(**k):
        return add(actual, 2026, 1, 9, **k) - add(budget, 2026, 1, 9, **k)
    out = pd.read_csv(cfg.RESULTS / "forecast_outlook.csv").set_index("method").variance_to_budget
    for x in (a - b, v(cc=330, cat="Fuel & Freight"), v(cc=510, cat="Professional Services"), v(cc=510, cat="Software & Cloud"),
              v(cc=310, cat="Overtime & Temp Labor"), out["Year to date vs. budget"], out["Last 3 months vs. budget"]):
        assert f"${round(float(x)):,}" in text, f"${round(float(x)):,} not in README"
