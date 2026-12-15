# QA report

An audit done after the project was built, starting from the raw files and not trusting the project's own totals. Date: December 15, 2026.

**Result: all 33 automated tests pass,** and the Power BI report and the workbook both open and show the same totals. What wasn't tested is listed at the end.

## 1. Issues found and fixed

| # | Where | Problem | Fix |
|---|---|---|---|
| 1 | Power BI | **The report wouldn't open.** Power BI Desktop reserves the table name `Measures`. Microsoft's own file checks didn't catch it; only opening the file did | Renamed the table to `Metrics` |
| 2 | Forecast | The method was first picked using the 2026 months it was also graded on, which makes a forecast look better than it is | Picked on 2025 only, then checked on 2026. The choice changed from "last 3 months" to "year to date" |
| 3 | Tests | Two of seven mistakes planted on purpose weren't caught: a wrong cost center budget and a typed-over forecast factor | Added checks for both. All seven are caught now |
| 4 | Excel | The "repeated rows" check compared the data with itself, so it couldn't fail | Rewrote it to count rows that share a line and month |
| 5 | Excel | The Explorer chart's axis started at $1.3M, which made small differences look huge | Axis starts at zero |
| 6 | Excel | Choosing a month that hasn't closed produced a believable but false "under budget" result | The month cell rejects it, and the report title says the month hasn't closed |
| 7 | Excel | The written summary said the security work "has cost $0" in periods before it happened | The sentence changes when there is nothing to report |
| 8 | Power BI | Some departments and categories were hidden behind scroll bars | Changed the layout so every bar and row shows |
| 9 | Python | The web dashboard script picked columns by position and crashed | Named the columns |
| 10 | README | A draft said fuel and cloud costs were "still growing." The data shows they've stayed high, not grown | Corrected to "at least 18% over every month since May" |
| 11 | Web dashboard | Tiny variances showed as "-$0K" | Shows $0 |

## 2. Tests run

**Automated** (`python -m pytest tests -v`, 33 passed). Totals are recalculated from the raw CSV files with plain Python and exact decimals, separate from the project's pandas code.

| Area | What is checked |
|---|---|
| Cleaning | Clean ledger matches the answer key saved before the mess was added. No repeated entries, missing values, or unmatched codes |
| Excel | Every department, cost center, category, month, quarter, and department forecast matches the independent totals, for seven different periods |
| Excel | All four forecast methods and five Explorer filter combinations, with no error cells in any of them |
| Edge cases | Spending with no budget, months with a net credit, months that haven't closed, and filters with no data at all |
| Forecast | Every forecast row rebuilt by hand. None uses a month after its cutoff |
| Power BI files | Every column, measure, and visual refers to something that exists |
| Web dashboard | Opened in a real browser, five filter combinations read off the screen |
| README | Headline dollar amounts match the data |

**By hand or with other tools**

| Check | Result |
|---|---|
| All six scripts in a new folder and a new Python environment, start to finish | Passed. Data files came out identical |
| Seven planted mistakes (wrong formula, typed-over number, divide by zero, repeated ID, wrong forecast, bad DAX column, wrong dashboard column) | All caught, after fix 3 |
| Power BI model loaded with Microsoft's Tabular library | 0 errors |
| 49 report files checked against Microsoft's published schemas | 0 errors |
| Report template opened in Power BI Desktop, data loaded from a local folder | All three pages display. Filters work and carry across pages |
| Published template opened in Power BI Desktop, data loaded from GitHub | Loads after choosing Anonymous. Overview totals match |
| Workbook opened in Microsoft Excel | Opens with no repair message. Charts, colors, and totals display |
| Web dashboard and portfolio pages at phone and desktop widths | No errors, no sideways scrolling |
| Search for passwords, keys, and personal file paths | None found |

## 3. Do the tools agree?

Fiscal year 2026, January through September:

| Number | Raw files | Excel | Power BI | Web |
|---|---:|---:|---:|---:|
| Budget to date | $13,832,400 | $13,832,400 | $13,832,400 | $13,832,400 |
| Actual to date | $13,975,798 | $13,975,798 | $13,975,798 | $13,975,798 |
| Variance | $143,398 | $143,398 | $143,398 | $143,398 |
| Full-year outlook | $18,413,556 | $18,413,556 | $18,413,556 | $18,413,556 |
| IT variance | $140,559 | $140,559 | $140,559 | $140,559 |

A department's outlook can differ by $1 between Excel and the dashboards (Sales shows $3,700,940 and $3,700,939), because Python rounds each forecast to the cent first.

## 4. What wasn't tested

- **Changing settings in Microsoft Excel.** The copy used was view-only, so the recalculation tests ran in LibreOffice.
- **The corrected `.pbip` project in Power BI Desktop.** The `.pbit` template was tested, and it's made from the same files.
- **Publishing to the Power BI web service.**
- **Real data.** Everything here is simulated, so real ledgers will have problems this cleaning script hasn't seen.
