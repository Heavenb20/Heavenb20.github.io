# Power BI setup

## Open it

| File | Use it when |
|---|---|
| `budget_variance.pbit` | You want to use the report. Double-click it, then click **Load**. |
| `budget_variance.pbip` | You want to read or change the model as text files. Keep the two folders next to it, and click **Refresh** after it opens. |

Both need [Power BI Desktop](https://www.microsoft.com/power-platform/products/power-bi/desktop) (free, Windows only). You don't need to sign in.

The data comes from this repository. If Power BI asks how to connect to `raw.githubusercontent.com`, choose **Anonymous**.

**To use your own copy of the files:** when it asks for `DataSource`, enter the path to your `data\clean\` folder, ending in a backslash. You can change it later under Home > Transform data > Edit parameters.

To keep a version with the data inside, use File > Save as and pick `.pbix`.

## The model

A star schema: three lookup tables around four fact tables.

| Table | One row is | Connects through |
|---|---|---|
| `dim_date` | a day, 2025 to 2026 | `date` |
| `dim_cost_center` | a cost center and its department | `cost_center` |
| `dim_account` | a GL account and its expense category | `gl_account` |
| `fact_actuals` | a ledger entry | date, cost center, account |
| `fact_budget` | a monthly budget line | date, cost center, account |
| `fact_forecast` | a monthly forecast line, for each version (3+9, 6+6, 9+3) | date, cost center, account |
| `fact_revenue` | a month and sales channel | date |
| `Metrics` | nothing; it holds the 24 measures | |

All relationships are one-to-many and filter in one direction, from lookup to fact. Every measure is explained in [`DAX_MEASURES.md`](DAX_MEASURES.md).

## Check that it loaded correctly

With Fiscal year set to 2026 and everything else on All, you should see:

| Page | Number | Value |
|---|---|---:|
| Overview | Budget to date | $13,832,400 |
| Overview | Actual to date | $13,975,798 |
| Overview | Variance | $143,398 (1.0%) |
| Overview | Full-year budget used | 76.6% |
| Overview | Lines flagged over budget | 4 |
| Forecast | Full-year outlook | $18,413,556 |
| Forecast | Outlook vs. budget | $157,256 (0.9%) |
| Forecast | Q3 actual vs. June forecast | 3.1% |

These match the Excel workbook's Summary and Forecast sheets.
