# 05_build_powerbi.py
# Writes the Power BI project (PBIP): the data model, every DAX measure, and three report pages,
# as the plain-text files Power BI Desktop reads. Also writes the DAX reference in powerbi/.

import json
import shutil
import uuid

import config as cfg

PBI = cfg.ROOT / "powerbi"
MODEL = PBI / "budget_variance.SemanticModel"
REPORT = PBI / "budget_variance.Report"
DATA_URL = "https://raw.githubusercontent.com/Heavenb20/heavenb20.github.io/main/budget-variance-analysis/data/clean/"
BASE_THEME = "Fluent2-CY26SU10"


def uid(text):
    """Same ID every run, so rebuilding doesn't change files that didn't change."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "budget-variance/" + text))


# ================================================================ model
TYPES = {"int64": "Int64.Type", "string": "type text", "dateTime": "type date", "double": "type number"}
USD, PCT = '\\$#,0;(\\$#,0);\\$0', "0.0%;(0.0%);0.0%"
# table: [(column, type, extra properties)]
TABLES = {
    "dim_date": [("date", "dateTime", {"isKey": None}), ("month_start", "dateTime", {}), ("fiscal_year", "int64", {}),
                 ("quarter", "string", {}), ("month_num", "int64", {"isHidden": None}),
                 ("month_name", "string", {"sortByColumn": "month_num"}), ("is_closed", "int64", {"isHidden": None})],
    "dim_cost_center": [("cost_center", "int64", {"isKey": None}), ("cost_center_name", "string", {}), ("department", "string", {})],
    "dim_account": [("gl_account", "int64", {"isKey": None}), ("category", "string", {}), ("category_group", "string", {})],
    "fact_actuals": [("entry_id", "string", {}), ("post_date", "dateTime", {}), ("month_start", "dateTime", {"isHidden": None}),
                     ("cost_center", "int64", {"isHidden": None}), ("gl_account", "int64", {"isHidden": None}),
                     ("vendor", "string", {}), ("amount", "double", {})],
    "fact_budget": [("month_start", "dateTime", {"isHidden": None}), ("cost_center", "int64", {"isHidden": None}),
                    ("gl_account", "int64", {"isHidden": None}), ("budget_amount", "double", {})],
    "fact_forecast": [("version", "string", {}), ("month_start", "dateTime", {"isHidden": None}),
                      ("cost_center", "int64", {"isHidden": None}), ("gl_account", "int64", {"isHidden": None}),
                      ("forecast_amount", "double", {})],
    "fact_revenue": [("month_start", "dateTime", {"isHidden": None}), ("channel", "string", {}),
                     ("budget_revenue", "double", {}), ("actual_revenue", "double", {})],
}
RELATIONSHIPS = [
    ("fact_actuals.post_date", "dim_date.date"), ("fact_budget.month_start", "dim_date.date"),
    ("fact_forecast.month_start", "dim_date.date"), ("fact_revenue.month_start", "dim_date.date"),
    ("fact_actuals.cost_center", "dim_cost_center.cost_center"), ("fact_budget.cost_center", "dim_cost_center.cost_center"),
    ("fact_forecast.cost_center", "dim_cost_center.cost_center"),
    ("fact_actuals.gl_account", "dim_account.gl_account"), ("fact_budget.gl_account", "dim_account.gl_account"),
    ("fact_forecast.gl_account", "dim_account.gl_account"),
]
# (folder, name, format, what it means, DAX)
MEASURES = [
    ("1 Budget vs. actual", "Full-Year Budget", USD, "Budget for every month in view, closed or not.",
     "SUM(fact_budget[budget_amount])"),
    ("1 Budget vs. actual", "Budget to Date", USD, "Budget for closed months only, so it can be compared with actuals.",
     "CALCULATE([Full-Year Budget], KEEPFILTERS(dim_date[is_closed] = 1))"),
    ("1 Budget vs. actual", "Actual", USD, "Operating expenses posted to the ledger. Credits are negative and reduce it.",
     "SUM(fact_actuals[amount])"),
    ("1 Budget vs. actual", "Variance $", USD, "Actual minus budget. Positive means over budget.",
     "[Actual] - [Budget to Date]"),
    ("1 Budget vs. actual", "Variance %", PCT, "Blank when there was no budget, instead of a divide-by-zero error.",
     "DIVIDE([Variance $], [Budget to Date])"),
    ("1 Budget vs. actual", "Budget Used %", "0.0%", "Share of the full-year budget already spent.",
     "DIVIDE([Actual], [Full-Year Budget])"),
    ("1 Budget vs. actual", "Same Months Last Year", USD, "Last year's actuals for the months that have closed this year.",
     "CALCULATE(\n\tCALCULATE([Actual], SAMEPERIODLASTYEAR(dim_date[date])),\n\tKEEPFILTERS(dim_date[is_closed] = 1)\n)"),
    ("2 Flags", "Flag Threshold $", "\\$#,0", "Smallest dollar variance worth flagging.", str(cfg.MATERIAL_DOLLARS)),
    ("2 Flags", "Flag Threshold %", "0%", "Smallest percent variance worth flagging.", str(cfg.MATERIAL_PCT)),
    ("2 Flags", "Status", None, "Over or Under only when a variance passes both thresholds.",
     'VAR v = [Variance $]\nVAR b = [Budget to Date]\nRETURN\n\tSWITCH(\n\t\tTRUE(),\n\t\tISBLANK(v), BLANK(),\n'
     '\t\tABS(v) < [Flag Threshold $], "On track",\n\t\tb = 0, "Over: no budget",\n'
     '\t\tABS(DIVIDE(v, b)) < [Flag Threshold %], "On track",\n\t\tv > 0, "Over",\n\t\t"Under"\n\t)'),
    ("2 Flags", "Status Color", None, "Text color for variance columns: red over, green under, gray on track.",
     'SWITCH(\n\tLEFT([Status], 4),\n\t"Over", "#A32020",\n\t"Unde", "#17643A",\n\t"#4A5263"\n)'),
    ("2 Flags", "Lines Over Budget", "0", "How many cost center and category lines are flagged Over.",
     'COUNTROWS(\n\tFILTER(\n\t\tSUMMARIZE(fact_actuals, dim_cost_center[cost_center], dim_account[category]),\n'
     '\t\tLEFT([Status], 4) = "Over"\n\t)\n)'),
    ("3 Forecast", "Forecast (9+3)", USD, "Forecast for months that haven't closed yet.",
     'CALCULATE(SUM(fact_forecast[forecast_amount]), fact_forecast[version] = "9+3")'),
    ("3 Forecast", "Full-Year Outlook", USD, "Actuals so far plus the forecast for the rest of the year.",
     "[Actual] + [Forecast (9+3)]"),
    ("3 Forecast", "Outlook Variance $", USD, "Full-year outlook minus full-year budget.",
     "[Full-Year Outlook] - [Full-Year Budget]"),
    ("3 Forecast", "Outlook Variance %", PCT, "Outlook variance as a share of the full-year budget.",
     "DIVIDE([Outlook Variance $], [Full-Year Budget])"),
    ("3 Forecast", "Q3 Forecast Made in June", USD, "The 6+6 forecast for July through September 2026.",
     'CALCULATE(\n\tSUM(fact_forecast[forecast_amount]),\n\tfact_forecast[version] = "6+6",\n\tKEEPFILTERS(dim_date[is_closed] = 1)\n)'),
    ("3 Forecast", "Q3 Actual", USD, "Actuals for the same three months.",
     "CALCULATE([Actual], KEEPFILTERS(dim_date[date] >= DATE(2026, 7, 1)))"),
    ("3 Forecast", "Q3 Forecast Miss $", USD, "Actual minus forecast. Positive means spending came in higher than forecast.",
     "[Q3 Actual] - [Q3 Forecast Made in June]"),
    ("3 Forecast", "Q3 Forecast Miss %", PCT, "Forecast miss as a share of the forecast.",
     "DIVIDE([Q3 Forecast Miss $], [Q3 Forecast Made in June])"),
    ("4 Revenue", "Revenue", USD, "Actual revenue. Not split by department or category.", "SUM(fact_revenue[actual_revenue])"),
    ("4 Revenue", "Revenue Budget to Date", USD, "Budgeted revenue for closed months.",
     "CALCULATE(SUM(fact_revenue[budget_revenue]), KEEPFILTERS(dim_date[is_closed] = 1))"),
    ("4 Revenue", "Revenue Variance $", USD, "Positive is good here: revenue came in above budget.",
     "[Revenue] - [Revenue Budget to Date]"),
    ("4 Revenue", "Expense Ratio", "0.0%", "Operating expenses as a share of revenue.", "DIVIDE([Actual], [Revenue])"),
]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path, obj):
    write(path, json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def table_tmdl(table, columns):
    out = [f"table {table}", f"\tlineageTag: {uid(table)}"]
    if table == "dim_date":
        out.append("\tdataCategory: Time")
    out.append("")
    for col, typ, extra in columns:
        out += [f"\tcolumn {col}", f"\t\tdataType: {typ}"]
        out += [f"\t\t{k}" if val is None else f"\t\t{k}: {val}" for k, val in extra.items()]
        if typ == "dateTime":
            out.append("\t\tformatString: yyyy-mm-dd")
        elif typ == "double":
            out.append(f"\t\tformatString: {USD}")
        out += [f"\t\tlineageTag: {uid(table + col)}", "\t\tsummarizeBy: none", f"\t\tsourceColumn: {col}", ""]
    types = ", ".join(f'{{"{c}", {TYPES[t]}}}' for c, t, _ in columns)
    out += [f"\tpartition {table} = m", "\t\tmode: import", "\t\tsource =", "\t\t\t\tlet",
            f'\t\t\t\t    Source = LoadCsv("{table}.csv"),',
            f"\t\t\t\t    Typed = Table.TransformColumnTypes(Source, {{{types}}}, \"en-US\")",
            "\t\t\t\tin", "\t\t\t\t    Typed", ""]
    return "\n".join(out)


def measures_tmdl():
    out = ["table Metrics", f"\tlineageTag: {uid('Metrics')}", ""]
    for folder, nm, fmt, why, dax in MEASURES:
        out.append(f"\t/// {why}")
        if "\n" in dax:
            out.append(f"\tmeasure '{nm}' =")
            out += ["\t\t\t" + ln for ln in dax.split("\n")]
        else:
            out.append(f"\tmeasure '{nm}' = {dax}")
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out += [f"\t\tdisplayFolder: {folder}", f"\t\tlineageTag: {uid('m' + nm)}", ""]
    out += ["\tcolumn x", "\t\tdataType: string", "\t\tisHidden", f"\t\tlineageTag: {uid('Metricsx')}", "\t\tsummarizeBy: none",
            "\t\tsourceColumn: x", "", "\tpartition Metrics = m", "\t\tmode: import",
            '\t\tsource = #table(type table [x = text], {})', ""]
    return "\n".join(out)


for folder in (MODEL, REPORT):
    shutil.rmtree(folder, ignore_errors=True)
d = MODEL / "definition"
write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1601\n")
write(d / "model.tmdl", "\n".join(
    ["model Model", "\tculture: en-US", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-US",
     "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
     "annotation __PBI_TimeIntelligenceEnabled = 0", "",
     f"annotation PBI_QueryOrder = {json.dumps(['DataSource', 'LoadCsv'] + list(TABLES) + ['Metrics'])}", ""]
    + [f"ref table {t}" for t in list(TABLES) + ["Metrics"]] + [""]))
write(d / "expressions.tmdl", "\n".join([
    "/// Where the CSV files are. A web address, or a local folder path ending in \\",
    f'expression DataSource = "{DATA_URL}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
    f"\tlineageTag: {uid('DataSource')}", "",
    "/// Reads one CSV from DataSource and uses its first row as column names.", "expression LoadCsv =",
    "\t\t(file as text) as table =>", "\t\tlet",
    '\t\t    Raw = if Text.StartsWith(DataSource, "http") then Web.Contents(DataSource & file) else File.Contents(DataSource & file),',
    '\t\t    Csv = Csv.Document(Raw, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
    "\t\t    Promoted = Table.PromoteHeaders(Csv, [PromoteAllScalars = true])", "\t\tin", "\t\t    Promoted",
    f"\tlineageTag: {uid('LoadCsv')}", ""]))
write(d / "relationships.tmdl", "\n".join(
    f"relationship {uid(a + b)}\n\tfromColumn: {a}\n\ttoColumn: {b}\n" for a, b in RELATIONSHIPS))
for t, cols in TABLES.items():
    write(d / "tables" / f"{t}.tmdl", table_tmdl(t, cols))
write(d / "tables" / "Metrics.tmdl", measures_tmdl())
write_json(MODEL / "definition.pbism", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
    "version": "4.2", "settings": {}})

# ================================================================ report
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
INK, MUTED, GRAY, BLUE, LIGHT = "#1D2330", "#667085", "#AEB6C2", "#257DE0", "#9DC8F7"


def lit(x):
    return {"expr": {"Literal": {"Value": x}}}


def hexcolor(c):
    return {"solid": {"color": lit(f"'{c}'")}}


def col(table, c):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": c}}


def mea(m):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "Metrics"}}, "Property": m}}


def proj(field, label=None, active=False):
    kind = next(iter(field))
    ent, prop = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    p = {"field": field, "queryRef": f"{ent}.{prop}", "nativeQueryRef": label or prop}
    if active:
        p["active"] = True
    if label:
        p["displayName"] = label
    return p


pages = {}


def visual(page, vid, pos, vtype, roles=None, title=None, objects=None, sort=None, **extra):
    x, y, w, h = pos
    z = len(pages[page]["visuals"])
    vis = {"visualType": vtype}
    if roles:
        vis["query"] = {"queryState": {r: {"projections": p} for r, p in roles.items()}}
        if sort:
            vis["query"]["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": False}
    if objects:
        vis["objects"] = objects
    box = {"background": [{"properties": {"show": lit("true"), "color": hexcolor("#FFFFFF")}}],
           "border": [{"properties": {"show": lit("true"), "color": hexcolor("#E1E5EB"), "radius": lit("4D")}}]}
    if vtype == "textbox":
        box = {"background": [{"properties": {"show": lit("false")}}]}
    if title:
        box["title"] = [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontSize": lit("11D"), "bold": lit("true"),
                                        "fontColor": hexcolor(INK)}}]
        box["subTitle"] = [{"properties": {"show": lit("false")}}]
    vis["visualContainerObjects"] = box
    vis["drillFilterOtherVisuals"] = True
    name = f"{page}_{vid}"
    c = {"$schema": SCHEMA + "visualContainer/2.13.0/schema.json", "name": name,
         "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}, "visual": vis}
    if extra.get("filters"):
        c["filterConfig"] = {"filters": extra["filters"]}
    pages[page]["visuals"].append(c)


def page(pid, title, heading, sub):
    pages[pid] = {"title": title, "visuals": []}
    visual(pid, "title", (12, 0, 1248, 58), "textbox", objects={"general": [{"properties": {"paragraphs": [
        {"textRuns": [{"value": heading, "textStyle": {"fontWeight": "bold", "fontSize": "16pt", "color": INK}}]},
        {"textRuns": [{"value": sub, "textStyle": {"fontSize": "9pt", "color": MUTED}}]}]}}]})
    slicers = [("dim_date", "fiscal_year", "Fiscal year"), ("dim_date", "quarter", "Quarter"), ("dim_date", "month_name", "Month"),
               ("dim_cost_center", "department", "Department"), ("dim_account", "category", "Expense category")]
    for i, (t, c, lab) in enumerate(slicers):
        obj = {"data": [{"properties": {"mode": lit("'Dropdown'")}}],
               "header": [{"properties": {"show": lit("true"), "text": lit(f"'{lab}'")}}]}
        if c == "fiscal_year":
            obj["selection"] = [{"properties": {"singleSelect": lit("true")}}]
            obj["general"] = [{"properties": {"filter": {"filter": {
                "Version": 2, "From": [{"Name": "d", "Entity": t, "Type": 0}],
                "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "d"}}, "Property": c}}],
                                                "Values": [[{"Literal": {"Value": f"{cfg.AS_OF_YEAR}L"}}]]}}}]}}}}]
        visual(pid, "slicer_" + c, (20 + i * 250, 60, 240, 56), "slicer", {"Values": [proj(col(t, c), lab, True)]}, objects=obj)
        pages[pid]["visuals"][-1]["visual"]["syncGroup"] = {"groupName": c, "fieldChanges": True, "filterChanges": True}


def cards(pid, items, y=122, h=68):
    w = (1240 - 10 * (len(items) - 1)) / len(items)
    for i, (m, lab) in enumerate(items):
        visual(pid, f"card{i + 1}", (round(20 + i * (w + 10), 1), y, round(w, 1), h), "cardVisual", {"Data": [proj(mea(m), lab)]},
               objects={"value": [{"properties": {"labelDisplayUnits": lit("1D"), "fontSize": lit("20D"), "fontColor": hexcolor(INK)},
                                   "selector": {"id": "default"}}],
                        "label": [{"properties": {"fontSize": lit("10D"), "fontColor": hexcolor(MUTED)}, "selector": {"id": "default"}}]})


def series_colors(pairs):
    return {"dataPoint": [{"properties": {"fill": hexcolor(c)}, "selector": {"metadata": f"Metrics.{m}"}} for m, c in pairs]}


# Tighter rows so every department and category fits without scrolling
COMPACT = {"grid": [{"properties": {"rowPadding": lit("0D")}}], "values": [{"properties": {"fontSize": lit("9D")}}],
           "columnHeaders": [{"properties": {"fontSize": lit("9D")}}], "total": [{"properties": {"fontSize": lit("9D")}}]}
# Variance bars: labels on the bars instead of a value axis
BARS = {"categoryAxis": [{"properties": {"fontSize": lit("8D"), "preferredCategoryWidth": lit("8D"), "innerPadding": lit("35L"),
                                         "showAxisTitle": lit("false"), "maxMarginFactor": lit("40L")}}],
        "valueAxis": [{"properties": {"show": lit("false"), "gridlineShow": lit("false")}}],
        "labels": [{"properties": {"show": lit("true"), "labelPosition": lit("'OutsideEnd'"), "fontSize": lit("8D"), "labelDisplayUnits": lit("1D"), "color": hexcolor(INK)}}]}
THOUSANDS = {"valueAxis": [{"properties": {"start": lit("0D"), "labelDisplayUnits": lit("1000000D"), "labelPrecision": lit("1L"), "showAxisTitle": lit("false")}}]}


def with_colors(base, colors):
    """Combine table formatting with the status text colors."""
    return {**base, "values": base["values"] + colors["values"]}


ONE_COLOR = {"dataPoint": [{"properties": {"fill": hexcolor(BLUE)}}]}


def status_color(*measures):
    """Color a table column's text with the Status Color measure."""
    return {"values": [{"properties": {"fontColor": {"solid": {"color": {"expr": mea("Status Color")}}}},
                        "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"Metrics.{m}"}} for m in measures]}


NOTE = "Tidewell Supply Co. is fictional; data is simulated. Actuals through September 2026. Variance = actual minus budget, so positive is over budget."
page("overview", "Overview", "Budget vs. Actual Overview", NOTE)
cards("overview", [("Budget to Date", "Budget to date"), ("Actual", "Actual to date"), ("Variance $", "Variance ($)"),
                   ("Variance %", "Variance (%)"), ("Budget Used %", "Full-year budget used"), ("Lines Over Budget", "Lines flagged over budget")])
visual("overview", "trend", (20, 196, 410, 262), "clusteredColumnChart",
       {"Category": [proj(col("dim_date", "month_name"), "Month", True)],
        "Y": [proj(mea("Full-Year Budget"), "Budget"), proj(mea("Actual"))]},
       "Spending by month", {**series_colors([("Full-Year Budget", GRAY), ("Actual", BLUE)]), **THOUSANDS}, (col("dim_date", "month_name"), "Ascending"))
visual("overview", "deptvar", (440, 196, 410, 262), "clusteredBarChart",
       {"Category": [proj(col("dim_cost_center", "department"), "Department", True)], "Y": [proj(mea("Variance $"), "Variance ($)")]},
       "Variance by department (right is over budget)", {**ONE_COLOR, **BARS}, (mea("Variance $"), "Descending"))
visual("overview", "cat", (860, 196, 400, 516), "clusteredBarChart",
       {"Category": [proj(col("dim_account", "category"), "Category", True)], "Y": [proj(mea("Variance $"), "Variance ($)")]},
       "Variance by expense category", {**ONE_COLOR, **BARS}, (mea("Variance $"), "Descending"))
visual("overview", "depttable", (20, 464, 830, 248), "tableEx",
       {"Values": [proj(col("dim_cost_center", "department"), "Department")] + [proj(mea(m), lab) for m, lab in
        [("Budget to Date", "Budget"), ("Actual", "Actual "), ("Variance $", "Variance ($)"), ("Variance %", "Variance (%)"), ("Status", "Status "),
         ("Budget Used %", "Full-year budget used"), ("Same Months Last Year", "Last year")]]},
       "Department scorecard", with_colors(COMPACT, status_color("Variance $", "Variance %", "Status")), (mea("Variance $"), "Descending"))

page("detail", "Variance Detail", "Where the Variance Comes From", "Open a department to see its cost centers, then its categories. " + NOTE)
visual("detail", "matrix", (20, 124, 870, 272), "pivotTable",
       {"Rows": [proj(col("dim_cost_center", "department"), "Department", True), proj(col("dim_cost_center", "cost_center_name"), "Cost center"),
                 proj(col("dim_account", "category"), "Category")],
        "Values": [proj(mea(m), lab) for m, lab in [("Budget to Date", "Budget"), ("Actual", "Actual "), ("Variance $", "Variance ($)"),
                                                    ("Variance %", "Variance (%)"), ("Budget Used %", "Budget used"), ("Status", "Status ")]]},
       "Budget vs. actual by department, cost center, and category",
       with_colors({k: x for k, x in COMPACT.items() if k != "total"}, status_color("Variance $", "Variance %", "Status")))
visual("detail", "grid", (20, 404, 870, 308), "pivotTable",
       {"Rows": [proj(col("dim_account", "category"), "Category", True)], "Columns": [proj(col("dim_cost_center", "department"), "Department", True)],
        "Values": [proj(mea("Variance $"), "Variance ($)")]},
       "Variance ($) by category and department", with_colors(
           {"grid": [{"properties": {"rowPadding": lit("0D")}}], "values": [{"properties": {"fontSize": lit("8D")}}],
            "columnHeaders": [{"properties": {"fontSize": lit("8D"), "wordWrap": lit("true")}}], "rowHeaders": [{"properties": {"fontSize": lit("8D")}}]},
           status_color("Variance $")))
visual("detail", "catspend", (900, 124, 360, 412), "clusteredBarChart",
       {"Category": [proj(col("dim_account", "category"), "Category", True)],
        "Y": [proj(mea("Budget to Date"), "Budget"), proj(mea("Actual"), "Actual ")]},
       "Budget vs. actual by category", {**series_colors([("Budget to Date", GRAY), ("Actual", BLUE)]),
                                         "categoryAxis": BARS["categoryAxis"], **THOUSANDS}, (mea("Actual"), "Descending"))
visual("detail", "vendors", (900, 544, 360, 168), "tableEx",
       {"Values": [proj(col("fact_actuals", "vendor"), "Vendor"), proj(mea("Actual"), "Actual "), proj(mea("Same Months Last Year"), "Last year")]},
       "Spending by vendor", COMPACT, sort=(mea("Actual"), "Descending"))

page("forecast", "Forecast", "Full-Year Outlook and Forecast Accuracy", NOTE)
cards("forecast", [("Full-Year Budget", "Full-year budget"), ("Full-Year Outlook", "Full-year outlook"), ("Outlook Variance $", "Outlook vs. budget ($)"),
                   ("Outlook Variance %", "Outlook vs. budget (%)"), ("Q3 Forecast Miss %", "Q3 actual vs. June forecast")])
visual("forecast", "path", (20, 196, 1240, 244), "lineStackedColumnComboChart",
       {"Category": [proj(col("dim_date", "month_name"), "Month", True)], "Y": [proj(mea("Actual")), proj(mea("Forecast (9+3)"), "Forecast")],
        "Y2": [proj(mea("Full-Year Budget"), "Budget")]},
       "Actual, then forecast, against budget",
       {**series_colors([("Actual", BLUE), ("Forecast (9+3)", LIGHT), ("Full-Year Budget", INK)]),
        "valueAxis": [{"properties": {"start": lit("0D"), "labelDisplayUnits": lit("1000000D"), "labelPrecision": lit("1L"), "secShow": lit("false")}}]},
       (col("dim_date", "month_name"), "Ascending"))
visual("forecast", "outlook", (20, 448, 615, 264), "tableEx",
       {"Values": [proj(col("dim_cost_center", "department"), "Department")] + [proj(mea(m), lab) for m, lab in
        [("Full-Year Outlook", "Outlook"), ("Full-Year Budget", "Budget"), ("Outlook Variance $", "Variance ($)"), ("Outlook Variance %", "Variance (%)")]]},
       "Full-year outlook by department", COMPACT, (mea("Outlook Variance $"), "Descending"))
visual("forecast", "accuracy", (645, 448, 615, 264), "tableEx",
       {"Values": [proj(col("dim_cost_center", "department"), "Department")] + [proj(mea(m), lab) for m, lab in
        [("Q3 Forecast Made in June", "June forecast"), ("Q3 Actual", "Actual "), ("Q3 Forecast Miss $", "Miss ($)"), ("Q3 Forecast Miss %", "Miss (%)")]]},
       "Third quarter: June forecast vs. what happened", COMPACT, (mea("Q3 Forecast Miss $"), "Descending"))

r = REPORT / "definition"
for pid, p in pages.items():
    pname = p["name"] = pid
    write_json(r / "pages" / pname / "page.json", {
        "$schema": SCHEMA + "page/2.1.0/schema.json", "name": pname, "displayName": p["title"], "displayOption": "FitToPage",
        "height": 720, "width": 1280,
        "objects": {"background": [{"properties": {"color": hexcolor("#F5F6F8"), "transparency": lit("0D")}}]}})
    for vis in p["visuals"]:
        write_json(r / "pages" / pname / "visuals" / vis["name"] / "visual.json", vis)
order = [p["name"] for p in pages.values()]
write_json(r / "pages" / "pages.json", {"$schema": SCHEMA + "pagesMetadata/1.1.0/schema.json", "pageOrder": order, "activePageName": order[0]})
write_json(r / "version.json", {"$schema": SCHEMA + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
write_json(r / "report.json", {
    "$schema": SCHEMA + "report/3.3.0/schema.json",
    "themeCollection": {"baseTheme": {"name": BASE_THEME, "reportVersionAtImport": {"visual": "2.14.0", "report": "3.4.0", "page": "2.3.1"},
                                      "type": "SharedResources"}},
    "resourcePackages": [{"name": "SharedResources", "type": "SharedResources",
                          "items": [{"name": BASE_THEME, "path": f"BaseThemes/{BASE_THEME}.json", "type": "BaseTheme"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "exportDataMode": "AllowSummarized", "defaultDrillFilterOtherVisuals": True,
                 "allowChangeFilterTypes": True, "useEnhancedTooltips": True, "useDefaultAggregateDisplayName": True}})
theme = REPORT / "StaticResources" / "SharedResources" / "BaseThemes" / f"{BASE_THEME}.json"
theme.parent.mkdir(parents=True)
shutil.copy(PBI / "base_theme.json", theme)
write_json(REPORT / "definition.pbir", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
    "version": "4.0", "datasetReference": {"byPath": {"path": f"../{MODEL.name}"}}})
write_json(PBI / "budget_variance.pbip", {
    "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
    "version": "1.0", "artifacts": [{"report": {"path": REPORT.name}}], "settings": {"enableAutoRecovery": True}})

# ================================================================ DAX reference
md = ["# DAX measures", "", "Every measure in the Power BI model. All of them live in the `Metrics` table.",
      "This file is written by `05_build_powerbi.py` from the same list that builds the model, so the two always match.", ""]
last = None
for folder, nm, fmt, why, dax in MEASURES:
    if folder != last:
        md += [f"## {folder[2:]}", ""]
        last = folder
    body = dax.replace("\t", "    ")
    md += [f"**{nm}**: {why}", "", "```dax", f"{nm} =\n{body}" if "\n" in dax else f"{nm} = {body}", "```", ""]
write(PBI / "DAX_MEASURES.md", "\n".join(md))
print(f"Power BI project: {len(TABLES) + 1} tables, {len(RELATIONSHIPS)} relationships, {len(MEASURES)} measures, "
      f"{len(pages)} pages, {sum(len(p['visuals']) for p in pages.values())} visuals")
