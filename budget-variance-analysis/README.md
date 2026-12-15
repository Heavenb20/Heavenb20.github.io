# Where Is the Budget Slipping?

Finance teams compare what they planned to spend with what they actually spent every month. I wanted to learn how that works, so this project does the whole process for a made-up company: clean the data, build the Excel report, build the Power BI dashboard, and forecast the rest of the year.

**[Try the web version](https://heavenb20.github.io/budget-variance-analysis/dashboard/)** (nothing to install)

![Power BI overview page](charts/powerbi_overview.png)

> **The data isn't real.** Companies don't publish their ledgers, so I simulated one for Tidewell Supply Co., a fictional building-supply company. I also planted the problems in it, so this shows how I find a variance, not anything about a real business.

## The process

**1. Make the data, and make it messy.** Real exports are never clean, so mine has repeated rows, two date formats, amounts saved as text, and missing codes.

**2. Clean it.** 7,877 rows went in and 7,819 came out. I logged every fix in [`results/cleaning_log.csv`](results/cleaning_log.csv).

**3. Compare budget to actual.** Variance is actual minus budget, so positive means over. The percent is that number divided by the budget. If there was no budget, it says "n/a," because you can't divide by zero.

**4. Decide what counts as a problem.** A line only gets flagged if it's off by at least $25,000 *and* at least 5%. With only one of those rules, the report fills up with things that don't matter.

**5. Forecast the rest of the year.** I tested four simple methods on months that already happened and used the one that did best on 2025: each line's remaining budget, adjusted by how that line has been running so far.

**6. Check everything.** The tests recalculate the totals from the raw files and compare them with Excel and the dashboards. I also broke things on purpose to see if the tests would notice. Two mistakes got past them at first, so I added more checks. Details are in the [QA report](QA_REPORT.md).

## What I found

**The total looks fine, but the trend doesn't.** Spending is $143,398 over budget through September, which is only 1%. But it went from 1.3% under in the first quarter to 2.9% over in the third.

![Variance by month](charts/01_variance_by_month.png)

Four lines explain most of the overspending:

| Line | Over budget | What's going on |
|---|---:|---|
| IT security incident | $97,750 | Had no budget, but it's finished |
| Fuel and freight | $95,024 | Still running over every month |
| Baltimore overtime and temps | $77,454 | Covering open jobs |
| IT cloud software | $47,440 | Still running over every month |

**The scariest number wasn't the real problem.** Baltimore's overtime is 57.5% over budget. But the warehouse is also $74,728 under on salaries and benefits because of open jobs, so its labor is only $2,726 over in total.

**The year should end about $157,256 over budget.** If the last three months are a better guide, it's $243,418.

**What I'd do:** look at fuel and cloud software first, since those two haven't stopped.

## What was hard

The forecast only barely beat using the budget as is (3.9% average error vs. 4.1% on 2026). The version it would have made in June missed the third quarter by 3.1%, mostly because a marketing campaign got moved to the fall. A formula can't know that, so I left a column in the workbook for a person to adjust the forecast.

## What's in here

| File or folder | What it is |
|---|---|
| `excel/` | The workbook. Change the month on the Settings sheet and everything updates |
| `powerbi/` | The report, its [DAX measures](powerbi/DAX_MEASURES.md), and [how to open it](powerbi/SETUP.md) |
| `dashboard/` | The web version |
| `data/` | Raw and cleaned data |
| `01` to `06` `.py` | The steps above, in order |
| `tests/` | The checks |

## Run it yourself

```bash
pip install -r requirements.txt
python 01_generate_data.py
python 02_clean_data.py
python 03_forecast.py
python 04_build_workbook.py
python 05_build_powerbi.py
python 06_build_dashboard.py
python -m pytest tests
```

You'll get the same numbers every time. If you rebuild the workbook, open it in Excel once so the formulas fill in.

## Limitations

- Simulated spending is neater than real spending, so a real forecast would miss by more.
- It only covers operating expenses and revenue. There's no cost of goods sold, so there's no profit number.

**Tools:** Excel, Power BI, DAX, Python (pandas, openpyxl, matplotlib), HTML, CSS, JavaScript

*Heaven Brhanu, Information Science, University of Maryland*
