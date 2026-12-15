# 04_build_workbook.py
# Builds the Excel workbook. Only the Data sheets hold typed-in numbers; every total, variance,
# and forecast is an Excel formula, so changing a setting recalculates the whole file.

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

import config as cfg

v = pd.read_csv(cfg.CLEAN / "budget_vs_actual.csv", parse_dates=["month_start"])
rev = pd.read_csv(cfg.CLEAN / "fact_revenue.csv", parse_dates=["month_start"])
backtest = pd.read_csv(cfg.RESULTS / "forecast_backtest.csv")
clean_log = pd.read_csv(cfg.RESULTS / "cleaning_log.csv")
ledger = pd.read_csv(cfg.CLEAN / "fact_actuals.csv")

DEPTS = list(dict.fromkeys(d for _, d in cfg.COST_CENTERS.values()))
CATS = [c for c, _ in cfg.ACCOUNTS.values()]
LINES = v[["department", "cost_center", "cost_center_name", "gl_account", "category"]].drop_duplicates() \
    .sort_values(["cost_center", "gl_account"]).values.tolist()
METHODS = ["Year to date vs. budget", "Last 3 months vs. budget", "Budget as is", "Average month so far"]

# ---------------------------------------------------------------- look
NAVY, INK, MUTED, RULE, BAND = "1F2A44", "1D2330", "667085", "D5DAE1", "F3F5F8"
BLUE, GRAY, ORANGE = "257DE0", "AEB6C2", "F47230"
RED_F, RED_T, GRN_F, GRN_T, AMB_F, AMB_T = "FBE3E1", "A32020", "DDF1E3", "17643A", "FDF0D0", "7A5200"
USD = '$#,##0;($#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
thin = Side(style="thin", color=RULE)
top = Side(style="thin", color=NAVY)


def font(**k):
    return Font(name="Arial", size=k.pop("size", 10), color=k.pop("color", INK), **k)


def fill(c):
    return PatternFill("solid", start_color=c, end_color=c)


wb = Workbook()
wb.remove(wb.active)


def sheet(name, title, subtitle, widths, tab=NAVY):
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = tab
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[L(i)].width = w
    ws["B1"] = title
    ws["B1"].font = font(size=16, bold=True, color=NAVY)
    ws["B2"] = subtitle
    ws["B2"].font = font(color=MUTED)
    ws.row_dimensions[1].height = 26
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.oddFooter.center.text = "Tidewell Supply Co. (fictional) | &A | Page &P of &N"
    return ws


def put(ws, ref, value, fmt=None, **k):
    c = ws[ref]
    c.value = value
    align = k.pop("align", None)
    bg = k.pop("bg", None)
    c.font = font(**k)
    if fmt:
        c.number_format = fmt
    c.alignment = Alignment(horizontal=align, vertical="center")
    if bg:
        c.fill = fill(bg)
    return c


def header(ws, row, col, labels, height=30):
    for i, lab in enumerate(labels):
        c = ws.cell(row, col + i, lab)
        c.font = font(bold=True, color="FFFFFF")
        c.fill = fill(NAVY)
        c.alignment = Alignment(horizontal="left" if i == 0 else "right", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = height


def line(ws, row, c1, c2, total=False):
    for c in range(c1, c2 + 1):
        cell = ws.cell(row, c)
        cell.border = Border(top=top if total else None, bottom=thin)
        if total:
            cell.font = font(bold=True)
            cell.fill = fill(BAND)


def section(ws, ref, text):
    put(ws, ref, text, size=12, bold=True, color=NAVY)


def note(ws, ref, text, end_col=None, height=None):
    put(ws, ref, text, color=MUTED, size=9)
    if end_col:
        row = ws[ref].row
        ws.merge_cells(f"{ref}:{end_col}{row}")
        ws[ref].alignment = Alignment(wrap_text=True, vertical="top")
        if height:
            ws.row_dimensions[row].height = height


def var_pct(bud, act):
    """% variance. No budget means there is nothing to divide by, so say n/a instead of an error."""
    return f'=IF({bud}=0,IF({act}=0,0,"n/a"),({act}-{bud})/{bud})'


def status(bud, act):
    """Flag a line only when it passes both the dollar and the percent threshold."""
    return (f'=IF(ABS({act}-{bud})<MinDollars,"On track",IF({bud}=0,"Over: no budget",'
            f'IF(ABS({act}-{bud})/ABS({bud})<MinPct,"On track",IF({act}>{bud},"Over","Under"))))')


def flag_colors(ws, rng):
    tl = rng.split(":")[0].replace("$", "")
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({tl},4)="Over"'], fill=fill(RED_F), font=Font(color=RED_T, bold=True)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'{tl}="Under"'], fill=fill(GRN_F), font=Font(color=GRN_T, bold=True)))


def over_under(ws, rng):
    """Red when spending is over budget, green when under."""
    tl = rng.split(":")[0]
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'AND(ISNUMBER({tl}),{tl}>0.0005)'], font=Font(color=RED_T)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'AND(ISNUMBER({tl}),{tl}<-0.0005)'], font=Font(color=GRN_T)))


def tidy(chart, title, w, h, legend=True):
    chart.title = title
    chart.title.overlay = False
    chart.width, chart.height = w, h
    chart.roundedCorners = False
    chart.x_axis.delete = chart.y_axis.delete = False
    chart.y_axis.majorGridlines.spPr = GraphicalProperties(ln=None)
    chart.y_axis.majorGridlines.spPr.ln = LineProperties(solidFill="E4E7EC")
    if legend:
        chart.legend.position = "b"
        chart.legend.overlay = False
    else:
        chart.legend = None


def color(series, c):
    series.graphicalProperties.solidFill = c
    series.graphicalProperties.line.solidFill = c


def name(n, ref):
    wb.defined_names[n] = DefinedName(n, attr_text=ref)


N = len(v) + 4            # last data row
NR = len(rev) + 4
YR = "d_year,RptYear"
YTD = 'd_month,"<="&AsOf'

S = sheet("Summary", "Budget vs. Actual: Executive Summary", "", [2, 25, 14, 14, 14, 12, 16, 14, 14, 14, 2])
ST = sheet("Settings", "Settings", "Change the blue cells. Every other sheet recalculates.", [2, 34, 28, 70], "F47230")
M = sheet("Monthly", "Monthly and Quarterly Reporting", "", [2, 14, 14, 14, 14, 12, 14, 14, 14, 14, 14])
D = sheet("Departments", "Department and Cost Center Detail", "", [2, 30, 14, 14, 14, 12, 16, 15, 13, 15, 14])
C = sheet("Categories", "Expense Category Breakdown", "", [2, 27] + [14] * 10)
F = sheet("Forecast", "Full-Year Forecast", "", [2, 28] + [15] * 9)
R = sheet("Revenue", "Revenue and Expense Ratio", "", [2, 20] + [15] * 8)
X = sheet("Explorer", "Explorer", "Pick a year, department, category, or quarter in the blue cells. The table and chart update.",
          [2, 18, 24, 15, 15, 12, 16, 15], "F47230")
LI = sheet("Line Items", "Line Items", "", [2, 24, 9, 23, 9, 26, 13, 13, 13, 10, 16, 13, 13, 10, 10, 10, 13, 13, 13, 13, 13, 10])
CH = sheet("Checks", "Reconciliation Checks", "Each total is added up a second way. Every row should say OK.", [2, 58, 18, 18, 14, 10])
DT = sheet("Data", "Data: budget and actuals by cost center, account, and month",
           "From data/clean/budget_vs_actual.csv. Blank actuals are months that haven't closed. Columns L to N are formulas.",
           [13, 12, 9, 8, 24, 12, 23, 11, 26, 13, 14, 12, 14, 16], GRAY)
DR = sheet("Data Revenue", "Data: revenue by channel and month", "From data/clean/fact_revenue.csv.", [13, 12, 9, 8, 18, 16, 16], GRAY)

# ---------------------------------------------------------------- Data sheets
DT["A1"], DT["A2"], DT["B1"], DT["B2"] = DT["B1"].value, DT["B2"].value, None, None
DT["A1"].font, DT["A2"].font = font(size=16, bold=True, color=NAVY), font(color=MUTED)
header(DT, 4, 1, ["Month", "Fiscal year", "Quarter", "Month #", "Department", "Cost center", "Cost center name",
                  "GL account", "Category", "Budget", "Actual", "Line key", "Forecast", "Forecast made 3 months ago"])
first_li = 6
last_li = first_li + len(LINES) - 1
for i, r in enumerate(v.itertuples(index=False), start=5):
    act = None if pd.isna(r.actual_amount) else r.actual_amount
    for c, val in enumerate([r.month_start.to_pydatetime(), r.fiscal_year, r.quarter, r.month, r.department, r.cost_center,
                             r.cost_center_name, r.gl_account, r.category, r.budget_amount, act], start=1):
        cell = DT.cell(i, c, val)
        cell.font = font(size=9, color="0000FF" if c in (10, 11) else INK)
    DT.cell(i, 1).number_format = "mmm yyyy"
    DT.cell(i, 10).number_format = '#,##0;(#,##0);"-"'
    DT.cell(i, 11).number_format = '#,##0.00;(#,##0.00);"-"'
    DT.cell(i, 12, f'=F{i}*10000+H{i}').font = font(size=9)
    li = f"MATCH(L{i},li_key,0)"
    DT.cell(i, 13, f'=IF(OR(B{i}<>RptYear,D{i}<=AsOf),0,IF(Method="Average month so far",INDEX(li_avg,{li}),J{i}*INDEX(li_factor,{li})))')
    DT.cell(i, 14, f'=IF(OR(B{i}<>RptYear,D{i}>AsOf,D{i}<=AsOf-3,AsOf<=3),0,J{i}*INDEX(li_prior,{li}))')
    for c in (13, 14):
        DT.cell(i, c).number_format = '#,##0;(#,##0);"-"'
        DT.cell(i, c).font = font(size=9)
DT.freeze_panes = "A5"
DT.auto_filter.ref = f"A4:N{N}"
for n, col in dict(d_year="B", d_qtr="C", d_month="D", d_dept="E", d_cc="F", d_acct="H", d_cat="I", d_budget="J",
                   d_actual="K", d_key="L", d_forecast="M", d_prior="N").items():
    name(n, f"Data!${col}$5:${col}${N}")

DR["A1"], DR["A2"], DR["B1"], DR["B2"] = DR["B1"].value, DR["B2"].value, None, None
DR["A1"].font, DR["A2"].font = font(size=16, bold=True, color=NAVY), font(color=MUTED)
header(DR, 4, 1, ["Month", "Fiscal year", "Quarter", "Month #", "Channel", "Budget revenue", "Actual revenue"])
for i, r in enumerate(rev.itertuples(index=False), start=5):
    d = r.month_start
    act = None if pd.isna(r.actual_revenue) else r.actual_revenue
    for c, val in enumerate([d.to_pydatetime(), d.year, f"Q{(d.month - 1) // 3 + 1}", d.month, r.channel, r.budget_revenue, act], start=1):
        DR.cell(i, c, val).font = font(size=9, color="0000FF" if c > 5 else INK)
    DR.cell(i, 1).number_format = "mmm yyyy"
    for c in (6, 7):
        DR.cell(i, c).number_format = "#,##0"
DR.freeze_panes = "A5"
DR.auto_filter.ref = f"A4:G{NR}"
for n, col in dict(r_year="B", r_qtr="C", r_month="D", r_chan="E", r_budget="F", r_actual="G").items():
    name(n, f"'Data Revenue'!${col}$5:${col}${NR}")

# ---------------------------------------------------------------- Settings
header(ST, 4, 2, ["Setting", "Value", "What it does"], 22)
ST["C4"].alignment = ST["D4"].alignment = Alignment(horizontal="left", vertical="center")
settings = [
    ("Fiscal year", cfg.AS_OF_YEAR, "RptYear", "2025 or 2026."),
    ("Report through month (1 to 12)", cfg.AS_OF_MONTH, "AsOf", "9 = January through September. Must be a closed month."),
    ("Forecast method", METHODS[0], "Method", "How the remaining months are projected. See the Forecast sheet for how each one tested."),
    ("Flag if variance is at least ($)", cfg.MATERIAL_DOLLARS, "MinDollars", "A line is flagged only when it passes BOTH tests."),
    ("Flag if variance is at least (%)", cfg.MATERIAL_PCT, "MinPct", "Keeps small lines with big percentages out of the report."),
]
for i, (lab, val, nm, what) in enumerate(settings, start=5):
    put(ST, f"B{i}", lab)
    put(ST, f"C{i}", val, color="0000FF", bg="FFFFCC", align="left")
    put(ST, f"D{i}", what, color=MUTED)
    line(ST, i, 2, 4)
    name(nm, f"Settings!$C${i}")
ST["C8"].number_format, ST["C9"].number_format = "$#,##0", "0%"
for ref, dv in {"C5": DataValidation(type="list", formula1='"2025,2026"', showErrorMessage=True),
                "C6": DataValidation(type="whole", operator="between", formula1="1", formula2="LastClosed", showErrorMessage=True,
                                     error="That month hasn't closed yet."),
                "C7": DataValidation(type="list", formula1='"' + ",".join(METHODS) + '"', showErrorMessage=True)}.items():
    ST.add_data_validation(dv)
    dv.add(ref)
put(ST, "B11", "Last closed month in the data")
put(ST, "C11", "=SUMPRODUCT(MAX((d_year=RptYear)*ISNUMBER(d_actual)*d_month))", align="left")
put(ST, "D11", "Found from the data.", color=MUTED)
name("LastClosed", "Settings!$C$11")
put(ST, "B12", "Report period")
put(ST, "C12", '=IF(AsOf>LastClosed,"A MONTH THAT HAS NOT CLOSED",TEXT(DATE(RptYear,AsOf,1),"mmmm yyyy"))', align="left")
name("Period", "Settings!$C$12")
put(ST, "D12", '=IF(AsOf>LastClosed,"That month has no actuals yet. Pick an earlier one.","OK")', color=MUTED)
for r in (11, 12):
    line(ST, r, 2, 4)

section(ST, "B14", "How to read this workbook")
guide = [
    ("Variance ($)", "Actual minus budget. Positive means over budget, which is bad for expenses and good for revenue."),
    ("Variance (%)", "Variance ($) divided by budget. Shows n/a when there was no budget."),
    ("Budget used", "Year-to-date actual divided by the full-year budget."),
    ("Over / Under", "Passed both thresholds above. Everything else says On track."),
    ("Blue text", "A typed-in number. Black text is a formula."),
    ("Scope", "Operating expenses and revenue only. Cost of goods sold isn't in this dataset, so there is no profit figure."),
    ("Data", "Tidewell Supply Co. is fictional and the numbers are simulated."),
]
for i, (a, b) in enumerate(guide, start=15):
    put(ST, f"B{i}", a, bold=True)
    put(ST, f"C{i}", b)
section(ST, "B24", "What was cleaned before the data got here")
header(ST, 25, 2, ["Step", "Rows", "Detail"], 22)
ST["C25"].alignment = ST["D25"].alignment = Alignment(horizontal="left", vertical="center")
for i, r in enumerate(clean_log.itertuples(index=False), start=26):
    put(ST, f"B{i}", r.step)
    put(ST, f"C{i}", r.rows_affected, "#,##0", color="0000FF", align="left")
    put(ST, f"D{i}", r.detail, color=MUTED)
    line(ST, i, 2, 4)

# ---------------------------------------------------------------- Line Items
LI["B2"] = '="Every cost center and account, January through "&Period&". Use the filter arrows to sort or narrow."'
for ref, txt in (("G4", "Year to date"), ("L4", "Forecast"), ("N4", "Forecast factors")):
    put(LI, ref, txt, bold=True, color=NAVY)
header(LI, 5, 2, ["Department", "Cost center", "Cost center name", "GL account", "Category", "Budget", "Actual", "Variance ($)",
                  "Variance (%)", "Status", "Rest of year", "Full-year outlook", "Year to date", "Last 3 months", "In use",
                  "Average month", "Full-year budget", "Remaining budget", "Last 3 mo. budget", "Last 3 mo. actual",
                  "Factor 3 months ago"], 42)
for ref in ("C5", "D5", "E5", "F5"):
    LI[ref].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
for i, (dep, cc, ccn, ac, cat) in enumerate(LINES, start=first_li):
    for col, val in zip("BCDEF", [dep, cc, ccn, ac, cat]):
        put(LI, f"{col}{i}", val, align="left")
    k = f"d_key,$C{i}*10000+$E{i}"
    last3 = 'd_month,">"&AsOf-3'
    f = {
        "G": f"=SUMIFS(d_budget,{YR},{YTD},{k})", "H": f"=SUMIFS(d_actual,{YR},{YTD},{k})",
        "I": f"=H{i}-G{i}", "J": var_pct(f"G{i}", f"H{i}"), "K": status(f"G{i}", f"H{i}"),
        "L": f"=SUMIFS(d_forecast,{YR},{k})", "M": f"=H{i}+L{i}",
        "N": f"=IF(G{i}=0,0,H{i}/G{i})", "O": f"=IF(T{i}=0,0,U{i}/T{i})",
        "P": f'=IF(Method="Last 3 months vs. budget",O{i},IF(Method="Budget as is",1,N{i}))',
        "Q": f"=H{i}/AsOf", "R": f"=SUMIFS(d_budget,{YR},{k})", "S": f"=R{i}-G{i}",
        "T": f"=SUMIFS(d_budget,{YR},{YTD},{last3},{k})", "U": f"=SUMIFS(d_actual,{YR},{YTD},{last3},{k})",
        "V": f"=IF(G{i}-T{i}=0,0,(H{i}-U{i})/(G{i}-T{i}))",
    }
    for col, formula in f.items():
        put(LI, f"{col}{i}", formula, PCT if col == "J" else "0.000" if col in "NOPV" else USD, align="right" if col in "JK" else None)
    line(LI, i, 2, 22)
t = last_li + 1
put(LI, f"B{t}", "Total")
for col in "GHILMQRSTU":
    put(LI, f"{col}{t}", f"=SUM({col}{first_li}:{col}{last_li})", USD)
put(LI, f"J{t}", var_pct(f"G{t}", f"H{t}"), PCT)
line(LI, t, 2, 22, total=True)
LI_T = t
LI.freeze_panes = "G6"
LI.auto_filter.ref = f"B5:V{last_li}"
flag_colors(LI, f"K{first_li}:K{last_li}")
over_under(LI, f"I{first_li}:J{t}")
for n, col in dict(li_cc="C", li_acct="E", li_var="I", li_factor="P", li_avg="Q",
                   li_prior="V", li_rem="S", li_f1="N", li_f2="O").items():
    name(n, f"'Line Items'!${col}${first_li}:${col}${last_li}")
# numeric key column, kept out of the way on the right
LI.column_dimensions["X"].hidden = True
for i in range(first_li, last_li + 1):
    put(LI, f"X{i}", f"=C{i}*10000+E{i}")
name("li_key", f"'Line Items'!$X${first_li}:$X${last_li}")

# ---------------------------------------------------------------- Monthly
M["B2"] = '="Fiscal year "&RptYear&", actuals through "&Period'
header(M, 4, 2, ["Month", "Budget", "Actual", "Variance ($)", "Variance (%)", "Status", "YTD budget", "YTD actual",
                 "YTD variance ($)", "Same month last year"])
for i, mon in enumerate(cfg.MONTHS, start=5):
    m = i - 4
    open_ = f"$L{i}>AsOf"
    put(M, f"B{i}", mon)
    put(M, f"L{i}", m, color="FFFFFF", size=8)
    put(M, f"C{i}", f"=SUMIFS(d_budget,{YR},d_month,$L{i})", USD)
    put(M, f"D{i}", f'=IF({open_},"",SUMIFS(d_actual,{YR},d_month,$L{i}))', USD)
    put(M, f"E{i}", f'=IF({open_},"",D{i}-C{i})', USD)
    put(M, f"F{i}", f'=IF({open_},"",IF(C{i}=0,IF(D{i}=0,0,"n/a"),(D{i}-C{i})/C{i}))', PCT, align="right")
    put(M, f"G{i}", f'=IF({open_},"Not closed",{status(f"C{i}", f"D{i}")[1:]})', align="right")
    put(M, f"H{i}", f"=SUM(C$5:C{i})", USD)
    put(M, f"I{i}", f'=IF({open_},"",SUM(D$5:D{i}))', USD)
    put(M, f"J{i}", f'=IF({open_},"",I{i}-H{i})', USD)
    put(M, f"K{i}", f"=SUMIFS(d_actual,d_year,RptYear-1,d_month,$L{i})", USD)
    line(M, i, 2, 11)
put(M, "B17", "Year to date")
put(M, "C17", '=SUMIFS(C5:C16,L5:L16,"<="&AsOf)', USD)
put(M, "D17", "=SUM(D5:D16)", USD)
put(M, "E17", "=D17-C17", USD)
put(M, "F17", var_pct("C17", "D17"), PCT)
put(M, "G17", status("C17", "D17"))
put(M, "K17", '=SUMIFS(K5:K16,L5:L16,"<="&AsOf)', USD)
line(M, 17, 2, 11, total=True)
M["G17"].alignment = Alignment(horizontal="right")

section(M, "B20", "By quarter")
header(M, 21, 2, ["Quarter", "Budget", "Actual", "Variance ($)", "Variance (%)", "Status", "Months closed"])
for i in range(22, 26):
    q = i - 21
    put(M, f"B{i}", f"Q{q}")
    crit = f'{YR},d_qtr,$B{i},{YTD}'
    put(M, f"H{i}", f"=MAX(0,MIN(3,AsOf-{(q - 1) * 3}))", "0")
    put(M, f"C{i}", f"=SUMIFS(d_budget,{crit})", USD)
    put(M, f"D{i}", f"=SUMIFS(d_actual,{crit})", USD)
    put(M, f"E{i}", f"=D{i}-C{i}", USD)
    put(M, f"F{i}", var_pct(f"C{i}", f"D{i}"), PCT, align="right")
    put(M, f"G{i}", f'=IF(H{i}=0,"Not closed",{status(f"C{i}", f"D{i}")[1:]})', align="right")
    line(M, i, 2, 8)
put(M, "B26", "Year to date")
for col in "CDE":
    put(M, f"{col}26", f"=SUM({col}22:{col}25)", USD)
put(M, "F26", var_pct("C26", "D26"), PCT)
put(M, "H26", "=SUM(H22:H25)", "0")
line(M, 26, 2, 8, total=True)
note(M, "B27", "Quarter budgets count closed months only, so a partly closed quarter is compared fairly.", "H", 16)
for rng in ("E5:F17", "J5:J16", "E22:F26"):
    over_under(M, rng)
flag_colors(M, "G5:G17")
flag_colors(M, "G22:G25")
ch = BarChart()
ch.type, ch.gapWidth, ch.overlap = "col", 60, -5
ch.add_data(Reference(M, min_col=3, max_col=4, min_row=4, max_row=16), titles_from_data=True)
ch.set_categories(Reference(M, min_col=2, min_row=5, max_row=16))
color(ch.series[0], GRAY)
color(ch.series[1], BLUE)
ch.y_axis.number_format, ch.y_axis.scaling.min = '$#,##0,"K"', 0
tidy(ch, "Operating expenses by month", 25, 8.5)
M.add_chart(ch, "B30")
M.freeze_panes = "C5"

# ---------------------------------------------------------------- Departments
D["B2"] = '="Year to date, January through "&Period'
cols = ["Budget", "Actual", "Variance ($)", "Variance (%)", "Status", "Full-year budget", "Budget used", "Budget left", "Last year, same months"]
header(D, 4, 2, ["Department / cost center"] + cols)
row, dept_rows = 5, []
for dep in DEPTS:
    ccs = [(c, n) for c, (n, dd) in cfg.COST_CENTERS.items() if dd == dep]
    for label, field, crit, is_dep in [(dep, None, f"d_dept,$B{row}", True)] + \
            [(f"{c}  {n}", c, f"d_cc,{c}", False) for c, n in ccs]:
        put(D, f"B{row}", label, bold=is_dep)
        if not is_dep:
            D[f"B{row}"].alignment = Alignment(horizontal="left", vertical="center", indent=2)
            D.row_dimensions[row].outlineLevel = 1
        vals = {"C": f"=SUMIFS(d_budget,{YR},{YTD},{crit})", "D": f"=SUMIFS(d_actual,{YR},{YTD},{crit})",
                "E": f"=D{row}-C{row}", "F": var_pct(f"C{row}", f"D{row}"), "G": status(f"C{row}", f"D{row}"),
                "H": f"=SUMIFS(d_budget,{YR},{crit})", "I": f"=IF(H{row}=0,0,D{row}/H{row})", "J": f"=H{row}-D{row}",
                "K": f"=SUMIFS(d_actual,d_year,RptYear-1,{YTD},{crit})"}
        for col, formula in vals.items():
            put(D, f"{col}{row}", formula, PCT if col in "FI" else USD, bold=is_dep, align="right" if col in "FG" else None)
        line(D, row, 2, 11)
        if is_dep:
            for c in range(2, 12):
                D.cell(row, c).fill = fill(BAND)
            dept_rows.append(row)
        row += 1
DT_ROW = row
put(D, f"B{row}", "Total")
for col in "CDEHJK":
    put(D, f"{col}{row}", "=" + "+".join(f"{col}{r}" for r in dept_rows), USD)
put(D, f"F{row}", var_pct(f"C{row}", f"D{row}"), PCT)
put(D, f"G{row}", status(f"C{row}", f"D{row}"))
put(D, f"I{row}", f"=IF(H{row}=0,0,D{row}/H{row})", PCT)
line(D, row, 2, 11, total=True)
D[f"G{row}"].alignment = Alignment(horizontal="right")
over_under(D, f"E5:F{row}")
flag_colors(D, f"G5:G{row}")
put(D, f"B{row + 2}", '="Share of the year completed: "&TEXT(AsOf/12,"0.0%")&". Budget used above that can mean overspending, or just seasonal timing."', color=MUTED, size=9)
D.freeze_panes = "C5"

# ---------------------------------------------------------------- Categories
C["B2"] = '="Year to date, January through "&Period'
header(C, 4, 2, ["Category", "Budget", "Actual", "Variance ($)", "Variance (%)", "Status", "Share of spending", "Full-year budget", "Budget used"])
for i, cat in enumerate(CATS, start=5):
    crit = f"d_cat,$B{i}"
    put(C, f"B{i}", cat)
    vals = {"C": f"=SUMIFS(d_budget,{YR},{YTD},{crit})", "D": f"=SUMIFS(d_actual,{YR},{YTD},{crit})", "E": f"=D{i}-C{i}",
            "F": var_pct(f"C{i}", f"D{i}"), "G": status(f"C{i}", f"D{i}"), "H": f"=IF(D$17=0,0,D{i}/D$17)",
            "I": f"=SUMIFS(d_budget,{YR},{crit})", "J": f"=IF(I{i}=0,0,D{i}/I{i})"}
    for col, formula in vals.items():
        put(C, f"{col}{i}", formula, PCT if col in "FHJ" else USD, align="right" if col in "FG" else None)
    line(C, i, 2, 10)
put(C, "B17", "Total")
for col in "CDEHI":
    put(C, f"{col}17", f"=SUM({col}5:{col}16)", PCT if col == "H" else USD)
put(C, "F17", var_pct("C17", "D17"), PCT)
put(C, "G17", status("C17", "D17"))
put(C, "J17", "=IF(I17=0,0,D17/I17)", PCT)
line(C, 17, 2, 10, total=True)
C["G17"].alignment = Alignment(horizontal="right")
over_under(C, "E5:F17")
flag_colors(C, "G5:G17")
section(C, "B20", "Where the variance is: category by department ($)")
header(C, 21, 2, ["Category"] + DEPTS + ["Total"], 32)
for i, cat in enumerate(CATS, start=22):
    put(C, f"B{i}", cat)
    for j in range(len(DEPTS)):
        col = L(3 + j)
        crit = f"{YR},{YTD},d_cat,$B{i},d_dept,{col}$21"
        put(C, f"{col}{i}", f"=SUMIFS(d_actual,{crit})-SUMIFS(d_budget,{crit})", USD)
    put(C, f"K{i}", f"=SUM(C{i}:J{i})", USD, bold=True)
    line(C, i, 2, 11)
put(C, "B34", "Total")
for j in range(len(DEPTS) + 1):
    put(C, f"{L(3 + j)}34", f"=SUM({L(3 + j)}22:{L(3 + j)}33)", USD)
line(C, 34, 2, 11, total=True)
C.conditional_formatting.add("C22:J33", ColorScaleRule(start_type="num", start_value=-100000, start_color="8FCBA4",
                             mid_type="num", mid_value=0, mid_color="FFFFFF", end_type="num", end_value=100000, end_color="F1948A"))
note(C, "B35", "Red is over budget, green is under, white is close to budget.", "K", 16)
C.freeze_panes = "C5"

# ---------------------------------------------------------------- Forecast
F["B2"] = '="Actuals through "&Period&" plus "&(12-AsOf)&" forecast months. Method: "&Method'
header(F, 4, 2, ["Department", "Actual to date", "Forecast, rest of year", "Manual adjustment", "Full-year outlook", "Full-year budget",
                 "Variance ($)", "Variance (%)", "Status"], 32)
for i, dep in enumerate(DEPTS, start=5):
    put(F, f"B{i}", dep)
    crit = f"{YR},d_dept,$B{i}"
    put(F, f"E{i}", 0, USD, color="0000FF", bg="FFFFCC")
    for col, formula in {"C": f"=SUMIFS(d_actual,{crit},{YTD})", "D": f"=SUMIFS(d_forecast,{crit})", "F": f"=C{i}+D{i}+E{i}",
                         "G": f"=SUMIFS(d_budget,{crit})", "H": f"=F{i}-G{i}", "I": var_pct(f"G{i}", f"F{i}"),
                         "J": status(f"G{i}", f"F{i}")}.items():
        put(F, f"{col}{i}", formula, PCT if col == "I" else USD, align="right" if col in "IJ" else None)
    line(F, i, 2, 10)
put(F, "B13", "Total")
for col in "CDEFGH":
    put(F, f"{col}13", f"=SUM({col}5:{col}12)", USD)
put(F, "I13", var_pct("G13", "F13"), PCT)
put(F, "J13", status("G13", "F13"))
line(F, 13, 2, 10, total=True)
F["J13"].alignment = Alignment(horizontal="right")
note(F, "B14", "Manual adjustment is for things the math can't know, like a contract ending or a one-time repair. It starts at zero.", "J", 16)
over_under(F, "H5:I13")
flag_colors(F, "J5:J13")

section(F, "B17", "How much the method matters")
header(F, 18, 2, ["Method", "Rest of year", "Full-year outlook", "Variance to budget ($)", "Variance (%)", "Average error, 2025", "Average error, 2026", "In use"], 32)
avg_err = backtest.assign(yr=backtest.test.str[:4]).groupby(["method", "yr"]).wape_pct.mean() / 100
rest = {METHODS[0]: "=SUMPRODUCT(li_rem,li_f1)", METHODS[1]: "=SUMPRODUCT(li_rem,li_f2)",
        METHODS[2]: "=SUM(li_rem)", METHODS[3]: "=SUM(li_avg)*(12-AsOf)"}
for i, m in enumerate(METHODS, start=19):
    put(F, f"B{i}", m)
    put(F, f"C{i}", rest[m], USD)
    put(F, f"D{i}", f"=C$13+C{i}", USD)
    put(F, f"E{i}", f"=D{i}-G$13", USD)
    put(F, f"F{i}", f"=IF(G$13=0,0,E{i}/G$13)", PCT)
    put(F, f"G{i}", round(avg_err[(m, "2025")], 4), "0.0%", color="0000FF")
    put(F, f"H{i}", round(avg_err[(m, "2026")], 4), "0.0%", color="0000FF")
    put(F, f"I{i}", f'=IF(Method=B{i},"Yes","")', align="right", bold=True)
    line(F, i, 2, 9)
over_under(F, "E19:F22")
note(F, "B23", "Average error = total misses divided by total spending, by department and month, from 03_forecast.py (results/forecast_backtest.csv). "
     "The method was picked on 2025 and then checked on 2026.", "J", 28)

section(F, "B26", "Forecast vs. actual: the forecast made three months ago")
header(F, 27, 2, ["Department", "Forecast, last 3 months", "Actual, last 3 months", "Miss ($)", "Miss (%)", "Budget, last 3 months", "Actual vs. budget (%)"], 32)
for i, dep in enumerate(DEPTS, start=28):
    put(F, f"B{i}", dep)
    win = f'{YR},{YTD},d_month,">"&AsOf-3,d_dept,$B{i}'
    for col, formula in {"C": f"=SUMIFS(d_prior,{YR},d_dept,$B{i})", "D": f"=IF(AsOf<=3,0,SUMIFS(d_actual,{win}))", "E": f"=D{i}-C{i}",
                         "F": var_pct(f"C{i}", f"D{i}"), "G": f"=IF(AsOf<=3,0,SUMIFS(d_budget,{win}))", "H": var_pct(f"G{i}", f"D{i}")}.items():
        put(F, f"{col}{i}", formula, PCT if col in "FH" else USD, align="right" if col in "FH" else None)
    line(F, i, 2, 8)
put(F, "B36", "Total")
for col in "CDEG":
    put(F, f"{col}36", f"=SUM({col}28:{col}35)", USD)
put(F, "F36", var_pct("C36", "D36"), PCT)
put(F, "H36", var_pct("G36", "D36"), PCT)
line(F, 36, 2, 8, total=True)
over_under(F, "E28:F36")
over_under(F, "H28:H36")
note(F, "B37", "Always uses the year-to-date method. Needs at least four closed months; shows dashes before that.", "J", 16)

section(F, "B40", "Month by month")
header(F, 41, 2, ["Month", "Budget", "Actual", "Forecast"], 22)
for i, mon in enumerate(cfg.MONTHS, start=42):
    put(F, f"B{i}", mon)
    put(F, f"C{i}", f"=SUMIFS(d_budget,{YR},d_month,{i - 41})", USD)
    put(F, f"D{i}", f"=SUMIFS(d_actual,{YR},d_month,{i - 41},{YTD})", USD)
    put(F, f"E{i}", f"=SUMIFS(d_forecast,{YR},d_month,{i - 41})", USD)
    line(F, i, 2, 5)
put(F, "B54", "Full year")
for col in "CDE":
    put(F, f"{col}54", f"=SUM({col}42:{col}53)", USD)
line(F, 54, 2, 5, total=True)
ch = BarChart()
ch.type, ch.grouping, ch.overlap, ch.gapWidth = "col", "stacked", 100, 50
ch.add_data(Reference(F, min_col=4, max_col=5, min_row=41, max_row=53), titles_from_data=True)
ch.set_categories(Reference(F, min_col=2, min_row=42, max_row=53))
color(ch.series[0], BLUE)
color(ch.series[1], "9DC8F7")
ln = LineChart()
ln.add_data(Reference(F, min_col=3, min_row=41, max_row=53), titles_from_data=True)
ln.series[0].graphicalProperties.line.solidFill = INK
ln.series[0].graphicalProperties.line.width = 22000
ln.series[0].smooth = False
ch.y_axis.number_format, ch.y_axis.scaling.min = '$#,##0,"K"', 0
ch += ln
tidy(ch, "Actual, then forecast, against budget", 19, 8.5)
F.add_chart(ch, "G40")

# ---------------------------------------------------------------- Revenue
R["B2"] = '="Year to date, January through "&Period&". For revenue, a positive variance is good."'
header(R, 4, 2, ["Channel", "Budget", "Actual", "Variance ($)", "Variance (%)", "Share of revenue", "Last year, same months", "Growth"], 32)
RY = 'r_year,RptYear,r_month,"<="&AsOf'
for i, chn in enumerate(cfg.CHANNELS, start=5):
    put(R, f"B{i}", chn)
    for col, formula in {"C": f"=SUMIFS(r_budget,{RY},r_chan,$B{i})", "D": f"=SUMIFS(r_actual,{RY},r_chan,$B{i})", "E": f"=D{i}-C{i}",
                         "F": var_pct(f"C{i}", f"D{i}"), "G": f"=IF(D$8=0,0,D{i}/D$8)",
                         "H": f'=SUMIFS(r_actual,r_year,RptYear-1,r_month,"<="&AsOf,r_chan,$B{i})',
                         "I": f'=IF(H{i}=0,"n/a",D{i}/H{i}-1)'}.items():
        put(R, f"{col}{i}", formula, PCT if col in "FGI" else USD, align="right" if col in "FI" else None)
    line(R, i, 2, 9)
put(R, "B8", "Total")
for col in "CDEGH":
    put(R, f"{col}8", f"=SUM({col}5:{col}7)", PCT if col == "G" else USD)
put(R, "F8", var_pct("C8", "D8"), PCT)
put(R, "I8", '=IF(H8=0,"n/a",D8/H8-1)', PCT)
line(R, 8, 2, 9, total=True)
for rng in ("E5:F8", "I5:I8"):
    tl = rng.split(":")[0]
    R.conditional_formatting.add(rng, FormulaRule(formula=[f"AND(ISNUMBER({tl}),{tl}>0.0005)"], font=Font(color=GRN_T)))
    R.conditional_formatting.add(rng, FormulaRule(formula=[f"AND(ISNUMBER({tl}),{tl}<-0.0005)"], font=Font(color=RED_T)))
section(R, "B11", "Operating expenses as a share of revenue")
header(R, 12, 2, ["Month", "Budget revenue", "Actual revenue", "Budget expense", "Actual expense", "Budget ratio", "Actual ratio", "Difference (points)"], 32)
for i, mon in enumerate(cfg.MONTHS, start=13):
    m = i - 12
    closed = f"{m}<=AsOf"
    put(R, f"B{i}", mon)
    put(R, f"C{i}", f"=SUMIFS(r_budget,r_year,RptYear,r_month,{m})", USD)
    put(R, f"D{i}", f'=IF({closed},SUMIFS(r_actual,r_year,RptYear,r_month,{m}),"")', USD)
    put(R, f"E{i}", f"=Monthly!C{m + 4}", USD)
    put(R, f"F{i}", f"=Monthly!D{m + 4}", USD)
    put(R, f"G{i}", f"=IF(C{i}=0,0,E{i}/C{i})", "0.0%")
    put(R, f"H{i}", f'=IF({closed},IF(D{i}=0,0,F{i}/D{i}),"")', "0.0%")
    put(R, f"I{i}", f'=IF({closed},(H{i}-G{i})*100,"")', "0.0;(0.0);0.0")
    line(R, i, 2, 9)
put(R, "B25", "Year to date")
put(R, "C25", "=C8", USD)
put(R, "D25", "=D8", USD)
put(R, "E25", "=Monthly!C17", USD)
put(R, "F25", "=Monthly!D17", USD)
put(R, "G25", "=IF(C25=0,0,E25/C25)", "0.0%")
put(R, "H25", "=IF(D25=0,0,F25/D25)", "0.0%")
put(R, "I25", "=(H25-G25)*100", "0.0;(0.0);0.0")
line(R, 25, 2, 9, total=True)

# ---------------------------------------------------------------- Explorer
picks = [("Fiscal year", cfg.AS_OF_YEAR, '"2025,2026"'), ("Department", "All", None), ("Category", "All", None), ("Quarter", "All", '"All,Q1,Q2,Q3,Q4"')]
for j, opts in enumerate((["All"] + DEPTS, ["All"] + CATS)):
    for i, o in enumerate(opts, start=5):
        put(X, f"{'ZY'[j]}{i}", o)
X.column_dimensions["Y"].hidden = X.column_dimensions["Z"].hidden = True
for i, (lab, val, opts) in enumerate(picks, start=4):
    put(X, f"B{i}", lab, bold=True)
    put(X, f"C{i}", val, color="0000FF", bg="FFFFCC", align="left")
    dv = DataValidation(type="list", showErrorMessage=True,
                        formula1=opts or (f"$Z$5:$Z${5 + len(DEPTS)}" if lab == "Department" else f"$Y$5:$Y${5 + len(CATS)}"))
    X.add_data_validation(dv)
    dv.add(f"C{i}")
    line(X, i, 2, 3)
pick = 'd_year,$C$4,d_dept,IF($C$5="All","*",$C$5),d_cat,IF($C$6="All","*",$C$6),d_qtr,IF($C$7="All","*",$C$7)'
put(X, "E4", "Budget (closed months)", color=MUTED, size=9)
put(X, "E5", "Actual", color=MUTED, size=9)
put(X, "E6", "Variance ($)", color=MUTED, size=9)
put(X, "E7", "Variance (%)", color=MUTED, size=9)
put(X, "G4", '=SUMIFS(D10:D21,C10:C21,"Yes")', USD, bold=True)
put(X, "G5", "=SUM(E10:E21)", USD, bold=True)
put(X, "G6", "=G5-G4", USD, bold=True)
put(X, "G7", var_pct("G4", "G5"), PCT, bold=True, align="right")
header(X, 9, 2, ["Month", "Closed?", "Budget", "Actual", "Variance (%)", "Variance ($)"], 22)
for i, mon in enumerate(cfg.MONTHS, start=10):
    m = i - 9
    put(X, f"B{i}", mon)
    put(X, f"C{i}", f'=IF(SUMPRODUCT((d_year=$C$4)*(d_month={m})*ISNUMBER(d_actual))>0,"Yes","Not closed yet")', color=MUTED, align="right")
    put(X, f"D{i}", f"=SUMIFS(d_budget,{pick},d_month,{m})", USD)
    put(X, f"E{i}", f'=IF(C{i}="Yes",SUMIFS(d_actual,{pick},d_month,{m}),"")', USD)
    put(X, f"G{i}", f'=IF(C{i}="Yes",E{i}-D{i},"")', USD)
    put(X, f"F{i}", f'=IF(C{i}="Yes",IF(D{i}=0,IF(E{i}=0,0,"n/a"),(E{i}-D{i})/D{i}),"")', PCT, align="right")
    line(X, i, 2, 7)
over_under(X, "F10:G21")
over_under(X, "G6:G7")
ch = BarChart()
ch.type, ch.gapWidth, ch.overlap = "col", 60, -5
ch.add_data(Reference(X, min_col=4, max_col=5, min_row=9, max_row=21), titles_from_data=True)
ch.set_categories(Reference(X, min_col=2, min_row=10, max_row=21))
color(ch.series[0], GRAY)
color(ch.series[1], BLUE)
ch.y_axis.number_format, ch.y_axis.scaling.min = '$#,##0,"K"', 0
tidy(ch, "Budget vs. actual for this selection", 20, 8.5)
X.add_chart(ch, "B24")
note(X, "B22", "A month with a net credit (more refunds than spending) shows no bar. Its number is in the table.", "G", 16)

# ---------------------------------------------------------------- Summary
S["B2"] = '="Tidewell Supply Co. (fictional company, simulated data)  |  Fiscal year "&RptYear&", actuals through "&Period'
tot = DT_ROW
tiles = [("B", "Budget to date", f"=Departments!C{tot}", USD), ("C", "Actual to date", f"=Departments!D{tot}", USD),
         ("E", "Variance ($)", f"=Departments!E{tot}", USD), ("F", "Variance (%)", f"=Departments!F{tot}", PCT),
         ("H", "Full-year budget used", f"=Departments!I{tot}", PCT), ("I", "Full-year outlook vs. budget", "=Forecast!H13", USD)]
for rng in ("B4:B6", "C4:D6", "E4:E6", "F4:G6", "H4:H6", "I4:J6"):
    for r_ in S[rng]:
        for c in r_:
            c.fill = fill(BAND)
for a, b in (("C4", "D4"), ("C5", "D5"), ("F4", "G4"), ("F5", "G5"), ("I4", "J4"), ("I5", "J5")):
    S.merge_cells(f"{a}:{b}")
for col, lab, formula, fmt in tiles:
    put(S, f"{col}4", lab, size=9, color=MUTED, bg=BAND, align="left")
    put(S, f"{col}5", formula, fmt, size=15, bold=True, color=NAVY, bg=BAND, align="left")
S["H4"].alignment = Alignment(wrap_text=True, vertical="center")
S.row_dimensions[4].height, S.row_dimensions[5].height, S.row_dimensions[6].height = 26, 28, 6
over_under(S, "E5:G5")
over_under(S, "I5:J5")

section(S, "B8", "What this report says")


def li_var(cc, acct):
    return f"SUMIFS(li_var,li_cc,{cc},li_acct,{acct})"


def amount(x):
    return f'TEXT(ABS({x}),"$#,##0")'


def over(x):
    return f'IF({x}>=0," over"," under")'


wh = f"({li_var(310, 6010)}+{li_var(310, 6020)})"
story = [
    f'="Spending is "&{amount("E5")}&{over("E5")}&" budget year to date ("&TEXT(ABS(F5),"0.0%")&"). By quarter the variance went "'
    '&TEXT(Monthly!F22,"+0.0%;-0.0%")&IF(AsOf>3,", "&TEXT(Monthly!F23,"+0.0%;-0.0%"),"")&IF(AsOf>6,", "&TEXT(Monthly!F24,"+0.0%;-0.0%"),"")'
    '&IF(AsOf>9,", "&TEXT(Monthly!F25,"+0.0%;-0.0%"),"")&"."',
    f'="Fuel and freight is "&{amount(li_var(330, 6210))}&{over(li_var(330, 6210))}&" budget. Cloud software in IT is "&{amount(li_var(510, 6310))}&{over(li_var(510, 6310))}&"."',
    f'=IF({li_var(510, 6320)}=0,"IT had no unbudgeted security work in this period.","Security incident work in IT had no budget and has cost "&{amount(li_var(510, 6320))}&".")',
    f'="Baltimore Warehouse overtime and temps are "&{amount(li_var(310, 6030))}&{over(li_var(310, 6030))}&". Its salaries and benefits are "&{amount(wh)}&{over(wh)}&". Net: "&{amount(li_var(310, 6030) + "+" + wh)}&{over(li_var(310, 6030) + "+" + wh)}&"."',
    f'="On the current path the full year lands "&{amount("Forecast!H13")}&{over("Forecast!H13")}&" budget. The last-3-months method says "&{amount("Forecast!E20")}&{over("Forecast!E20")}&"."',
]
for i, s in enumerate(story, start=9):
    put(S, f"B{i}", s)
    S.merge_cells(f"B{i}:J{i}")
    S[f"B{i}"].alignment = Alignment(wrap_text=True, vertical="center")
    S.row_dimensions[i].height = 18
    line(S, i, 2, 10)
S.row_dimensions[9].height = S.row_dimensions[12].height = 30

section(S, "B16", "By department, year to date")
header(S, 17, 2, ["Department", "Budget", "Actual", "Variance ($)", "Variance (%)", "Status", "Budget used", "Full-year outlook", "Outlook vs. budget"], 32)
for i, (dep, dr) in enumerate(zip(DEPTS, dept_rows), start=18):
    put(S, f"B{i}", f"=Departments!B{dr}")
    for col, src in zip("CDEFGH", "CDEFGI"):
        put(S, f"{col}{i}", f"=Departments!{src}{dr}", PCT if col in "FH" else USD, align="right" if col in "FG" else None)
    put(S, f"I{i}", f"=Forecast!F{i - 13}", USD)
    put(S, f"J{i}", f"=Forecast!H{i - 13}", USD)
    line(S, i, 2, 10)
put(S, "B26", "Total")
for col in "CDEIJ":
    put(S, f"{col}26", f"=SUM({col}18:{col}25)", USD)
put(S, "F26", var_pct("C26", "D26"), PCT)
put(S, "G26", f"=Departments!G{tot}")
put(S, "H26", f"=Departments!I{tot}", PCT)
line(S, 26, 2, 10, total=True)
S["G26"].alignment = Alignment(horizontal="right")
over_under(S, "E18:F26")
over_under(S, "J18:J26")
flag_colors(S, "G18:G26")

ch = BarChart()
ch.type, ch.gapWidth, ch.overlap = "col", 60, -5
ch.add_data(Reference(M, min_col=3, max_col=4, min_row=4, max_row=16), titles_from_data=True)
ch.set_categories(Reference(M, min_col=2, min_row=5, max_row=16))
color(ch.series[0], GRAY)
color(ch.series[1], BLUE)
ch.y_axis.number_format, ch.y_axis.scaling.min = '$#,##0,"K"', 0
tidy(ch, "Budget vs. actual by month", 13.8, 8)
S.add_chart(ch, "B29")
ch = BarChart()
ch.type, ch.gapWidth = "bar", 50
ch.add_data(Reference(S, min_col=5, min_row=17, max_row=25), titles_from_data=True)
ch.set_categories(Reference(S, min_col=2, min_row=18, max_row=25))
color(ch.series[0], BLUE)
ch.series[0].invertIfNegative = False
ch.x_axis.scaling.orientation, ch.x_axis.tickLblPos = "maxMin", "low"
ch.y_axis.number_format = '$#,##0,"K";-$#,##0,"K";$0'
tidy(ch, "Variance by department ($)", 13.8, 8, legend=False)
S.add_chart(ch, "G29")

# ---------------------------------------------------------------- Checks
header(CH, 4, 2, ["Check", "Report total", "Second calculation", "Difference", "Result"], 22)
checks = [
    ("Department budget = Data sheet budget, year to date", f"=Departments!C{tot}", f"=SUMIFS(d_budget,{YR},{YTD})"),
    ("Department actual = Data sheet actual, year to date", f"=Departments!D{tot}", f"=SUMIFS(d_actual,{YR},{YTD})"),
    ("Category budget = department budget", "=Categories!C17", f"=Departments!C{tot}"),
    ("Category actual = department actual", "=Categories!D17", f"=Departments!D{tot}"),
    ("Monthly actual = quarterly actual", "=Monthly!D17", "=Monthly!D26"),
    ("Monthly budget = quarterly budget", "=Monthly!C17", "=Monthly!C26"),
    ("Monthly actual = department actual", "=Monthly!D17", f"=Departments!D{tot}"),
    ("Line item variance = department variance", f"='Line Items'!I{LI_T}", f"=Departments!E{tot}"),
    ("Category-by-department grid = total variance", "=Categories!K34", f"=Departments!E{tot}"),
    ("Summary outlook = actual + forecast + adjustments", "=Summary!I26", "=SUM(d_forecast)+Forecast!C13+Forecast!E13"),
    ("Cost centers add up to their departments (actual)", f"=Departments!D{tot}",
     "=" + "+".join(f"Departments!D{r}" for r in range(5, tot) if r not in dept_rows)),
    ("Forecast for the selected method = method table", "=SUM(d_forecast)", "=INDEX(Forecast!C19:C22,MATCH(Method,Forecast!B19:B22,0))"),
    ("All actuals in this workbook = clean ledger total", "=SUM(d_actual)", round(float(ledger.amount.sum()), 2)),
    ("Rows in the Data sheet", "=COUNT(d_key)", len(v)),
    ("Repeated rows in the Data sheet", "=SUMPRODUCT((COUNTIFS(d_key,d_key,d_year,d_year,d_month,d_month)>1)*1)", 0),
]
for i, (lab, a, b) in enumerate(checks, start=5):
    put(CH, f"B{i}", lab)
    put(CH, f"C{i}", a, "#,##0.00")
    put(CH, f"D{i}", b, "#,##0.00", color="0000FF" if not isinstance(b, str) else INK)
    put(CH, f"E{i}", f"=C{i}-D{i}", '#,##0.00;(#,##0.00);0.00')
    put(CH, f"F{i}", f'=IF(ABS(E{i})<0.01,"OK","CHECK")', align="right", bold=True)
    line(CH, i, 2, 6)
end = 4 + len(checks)
put(CH, f"B{end + 2}", "Overall", bold=True)
put(CH, f"F{end + 2}", f'=IF(COUNTIF(F5:F{end},"OK")=ROWS(F5:F{end}),"ALL OK","CHECK")', bold=True, align="right")
CH.conditional_formatting.add(f"F5:F{end + 2}", FormulaRule(formula=['RIGHT(F5,2)="OK"'], fill=fill(GRN_F), font=Font(color=GRN_T, bold=True)))
CH.conditional_formatting.add(f"F5:F{end + 2}", CellIsRule(operator="equal", formula=['"CHECK"'], fill=fill(RED_F), font=Font(color=RED_T, bold=True)))
put(S, "I8", "Reconciliation checks:", size=9, color=MUTED, align="right")
put(S, "J8", f"=Checks!F{end + 2}", size=9, bold=True, align="right")

for ws in (S, ST, M, D, C, F, R, X, CH):
    ws.page_setup.fitToHeight = 1               # one printed page each
S.page_setup.orientation = "portrait"
F.page_setup.orientation = "portrait"
LI.print_title_rows = "5:5"
DT.print_title_rows = DR.print_title_rows = "4:4"

cfg.WORKBOOK.parent.mkdir(exist_ok=True)
wb.save(cfg.WORKBOOK)
formulas = sum(1 for ws in wb for r in ws.iter_rows() for c in r if isinstance(c.value, str) and c.value.startswith("="))
print(f"Saved {cfg.WORKBOOK.name}: {len(wb.sheetnames)} sheets, {formulas:,} formulas")
