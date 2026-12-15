# Where Is the Budget Slipping?

A budget vs. actual analysis for **Tidewell Supply Co., a fictional building-materials distributor**. It starts with a messy ledger export and ends with the things a finance team sends out each month: an Excel workbook, a Power BI report, and a full-year forecast.

**[Open the interactive web version](https://heavenb20.github.io/budget-variance-analysis/dashboard/)** (no install needed)

> **About the data:** Tidewell isn't real, and I simulated all of its numbers. Real companies don't publish their ledgers. I also planted the patterns described below, like the fuel overrun and the open warehouse jobs, so the findings show how I track down a variance. They don't say anything about a real business.

![Power BI overview page](charts/powerbi_overview.png)

<details><summary>The other two report pages</summary>

![Power BI variance detail page](charts/powerbi_detail.png)

![Power BI forecast page](charts/powerbi_forecast.png)

</details>

## The situation

It's early October 2026. Tidewell just closed September, and leadership wants to know three things:

1. Are we on budget?
2. If not, where is it coming from?
3. Where will we finish the year?

The company has 8 departments, 15 cost centers, 12 expense categories, and an $18.3M operating expense budget for 2026.

## What I found

**1. The total looks fine. The trend doesn't.**
Spending is **$143,398 (1.0%) over budget** through September. But it was 1.3% under in the first quarter, 1.5% over in the second, and 2.9% over in the third.

![Variance by month](charts/01_variance_by_month.png)

**2. Four lines explain most of the overspending.**

| Line | Over budget | Why it matters |
|---|---:|---|
| IT: security incident work | $97,750 | No budget at all. It ended in July, so it shouldn't repeat |
| Fleet: fuel and freight | $95,024 (15.4%) | Still running over each month |
| Baltimore Warehouse: overtime and temps | $77,454 (57.5%) | Covering open jobs (see below) |
| IT: cloud software | $47,440 (15.7%) | Still running over each month |

![Variance by category](charts/02_variance_by_category.png)

**3. The biggest percentage isn't the biggest problem.**
Baltimore's overtime is 57.5% over budget, which looks alarming. But the same warehouse is $74,728 *under* on salaries and benefits because jobs are sitting open. Put together, its labor is only $2,726 over.

![Baltimore Warehouse labor](charts/03_warehouse_labor.png)

**4. The year is heading for about $157,000 over budget, and it could be more.**
My forecast lands at **$157,256 over (0.9%)**. If the last three months are a better guide than the whole year, it's $243,418.

![Outlook by method](charts/04_outlook_by_method.png)

## What I would recommend

- **Start with fuel and cloud software.** Both have run at least 18% over every month since May, and nothing suggests they'll stop. The security cost has ended, and the overtime is offset by unfilled jobs.
- **Update the fuel budget now** instead of explaining the same variance every month.
- **Decide on the open warehouse jobs.** Overtime costs about the same as filling them today, so the question is whether the team can keep it up.
- **Don't count on the marketing savings.** Marketing is $61,636 under budget, but that's mostly a campaign that moved from spring to fall. Brand advertising was 26% over in August and 51% over in September.

## How I did it

| File | What it does |
|---|---|
| `config.py` | Folders, the reporting month, flag thresholds, and the company's structure |
| `01_generate_data.py` | Simulates the budget, revenue, and a deliberately messy ledger |
| `02_clean_data.py` | Cleans the ledger and builds the tables everything else uses |
| `03_forecast.py` | Tests four forecast methods and builds the forecast |
| `04_build_workbook.py` | Builds the Excel workbook with live formulas |
| `05_build_powerbi.py` | Writes the Power BI model, measures, and report pages |
| `06_build_dashboard.py` | Packs the data for the web dashboard and draws the charts above |
| `tests/` | Recalculates everything from the raw files and compares |

```
budget-variance-analysis/
├── data/raw/         what finance would receive: ledger export, budget, revenue
├── data/clean/       cleaned tables (start here if you just want the data)
├── excel/            budget_variance_workbook.xlsx
├── powerbi/          Power BI files, DAX reference, and setup guide
├── dashboard/        the web version
├── results/          cleaning log and forecast tests
├── charts/           images in this README
└── QA_REPORT.md      what I checked, what broke, and what I fixed
```

### Cleaning

The export has 7,877 rows. I removed 58 repeated entries, put 938 dates in one format, turned 781 text amounts like `($1,250.00)` into numbers, filled 117 missing account codes, and fixed 870 department names. That left 7,819 entries. The counts are in [`results/cleaning_log.csv`](results/cleaning_log.csv).

### Formulas

| Measure | Formula |
|---|---|
| Variance ($) | Actual − Budget. **Positive means over budget** |
| Variance (%) | (Actual − Budget) ÷ Budget. Shows n/a when there is no budget |
| Budget used | Actual to date ÷ full-year budget |
| Flag | Over or Under only if the variance is at least $25,000 **and** at least 5% |
| Forecast for an open month | That month's budget × (actual to date ÷ budget to date), for each line |
| Full-year outlook | Actual to date + forecast for the open months |

Using both tests for a flag matters. With only a percent test, small lines fill the report. With only a dollar test, normal movement in payroll does.

### Choosing a forecast

I compared four simple methods on months that had already happened. I picked the winner using 2025 only, then checked it on 2026.

| Method | Average error, 2025 | Average error, 2026 |
|---|---:|---:|
| **Year to date vs. budget (used)** | **1.0%** | 3.9% |
| Last 3 months vs. budget | 1.1% | 3.7% |
| Budget as is | 1.2% | 4.1% |
| Average month so far | 4.7% | 6.9% |

**The honest result:** the forecast beats "just use the budget," but not by much. The forecast it would have made in June missed the third quarter by 3.1%, mostly because it couldn't know the marketing campaign was about to land. That's why the workbook has a manual adjustment column and shows all four methods side by side.

## The Excel workbook

[`excel/budget_variance_workbook.xlsx`](excel/budget_variance_workbook.xlsx) has 12 sheets and about 7,500 formulas. Only the data sheets hold typed-in numbers.

- **Summary:** key numbers, a written summary that updates itself, and a department scorecard
- **Settings:** change the year, month, forecast method, or flag thresholds, and every sheet recalculates
- **Monthly, Departments, Categories, Revenue:** variance reports with red and green formatting
- **Forecast:** full-year outlook, all four methods, and how the last forecast did
- **Explorer:** pick a department, category, or quarter from dropdowns. I used formulas here instead of a PivotTable, so it never needs a refresh
- **Line Items:** all 72 lines with filters
- **Checks:** 15 totals added up a second way

## The Power BI report

Open [`powerbi/budget_variance.pbit`](powerbi/budget_variance.pbit) in Power BI Desktop and click **Load**.

- **Three pages:** overview, variance detail, and forecast. The filters for year, quarter, month, department, and category carry across all of them
- **Star schema:** three lookup tables and four fact tables
- **24 DAX measures,** all explained in [`powerbi/DAX_MEASURES.md`](powerbi/DAX_MEASURES.md)

## Run it yourself

You need Python 3.11 or newer.

```bash
git clone https://github.com/Heavenb20/heavenb20.github.io.git
cd heavenb20.github.io/budget-variance-analysis
pip install -r requirements.txt

python 01_generate_data.py
python 02_clean_data.py
python 03_forecast.py
python 04_build_workbook.py
python 05_build_powerbi.py
python 06_build_dashboard.py

python -m pytest tests -v
```

The random seed is fixed, so you get the same numbers every time. If you rebuild the workbook, open it in Excel once so the formulas fill in. Some tests use LibreOffice to recalculate the workbook, and one opens the web dashboard in a Playwright browser. They're skipped if LibreOffice or Playwright isn't installed.

For more on the Power BI files, see [`powerbi/SETUP.md`](powerbi/SETUP.md).

## Limitations

- **The data is simulated.** Forecast errors this small are partly because simulated spending is tidier than the real thing.
- **Expenses and revenue only.** There's no cost of goods sold, so there's no profit number.
- **The forecast assumes lines keep running the way they have.** It doesn't know about price changes, new hires, or one-time costs.
- **Two years of history** isn't enough to model seasonality separately. The budget's own monthly pattern carries it.

**Tools:** Python (pandas, NumPy, openpyxl, matplotlib), Excel, Power BI, DAX, Power Query, HTML, CSS, JavaScript, pytest

*Heaven Brhanu, Information Science, University of Maryland*
