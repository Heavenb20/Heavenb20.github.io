# DAX measures

Every measure in the Power BI model. All of them live in the `Metrics` table.
This file is written by `05_build_powerbi.py` from the same list that builds the model, so the two always match.

## Budget vs. actual

**Full-Year Budget**: Budget for every month in view, closed or not.

```dax
Full-Year Budget = SUM(fact_budget[budget_amount])
```

**Budget to Date**: Budget for closed months only, so it can be compared with actuals.

```dax
Budget to Date = CALCULATE([Full-Year Budget], KEEPFILTERS(dim_date[is_closed] = 1))
```

**Actual**: Operating expenses posted to the ledger. Credits are negative and reduce it.

```dax
Actual = SUM(fact_actuals[amount])
```

**Variance $**: Actual minus budget. Positive means over budget.

```dax
Variance $ = [Actual] - [Budget to Date]
```

**Variance %**: Blank when there was no budget, instead of a divide-by-zero error.

```dax
Variance % = DIVIDE([Variance $], [Budget to Date])
```

**Budget Used %**: Share of the full-year budget already spent.

```dax
Budget Used % = DIVIDE([Actual], [Full-Year Budget])
```

**Same Months Last Year**: Last year's actuals for the months that have closed this year.

```dax
Same Months Last Year =
CALCULATE(
    CALCULATE([Actual], SAMEPERIODLASTYEAR(dim_date[date])),
    KEEPFILTERS(dim_date[is_closed] = 1)
)
```

## Flags

**Flag Threshold $**: Smallest dollar variance worth flagging.

```dax
Flag Threshold $ = 25000
```

**Flag Threshold %**: Smallest percent variance worth flagging.

```dax
Flag Threshold % = 0.05
```

**Status**: Over or Under only when a variance passes both thresholds.

```dax
Status =
VAR v = [Variance $]
VAR b = [Budget to Date]
RETURN
    SWITCH(
        TRUE(),
        ISBLANK(v), BLANK(),
        ABS(v) < [Flag Threshold $], "On track",
        b = 0, "Over: no budget",
        ABS(DIVIDE(v, b)) < [Flag Threshold %], "On track",
        v > 0, "Over",
        "Under"
    )
```

**Status Color**: Text color for variance columns: red over, green under, gray on track.

```dax
Status Color =
SWITCH(
    LEFT([Status], 4),
    "Over", "#A32020",
    "Unde", "#17643A",
    "#4A5263"
)
```

**Lines Over Budget**: How many cost center and category lines are flagged Over.

```dax
Lines Over Budget =
COUNTROWS(
    FILTER(
        SUMMARIZE(fact_actuals, dim_cost_center[cost_center], dim_account[category]),
        LEFT([Status], 4) = "Over"
    )
)
```

## Forecast

**Forecast (9+3)**: Forecast for months that haven't closed yet.

```dax
Forecast (9+3) = CALCULATE(SUM(fact_forecast[forecast_amount]), fact_forecast[version] = "9+3")
```

**Full-Year Outlook**: Actuals so far plus the forecast for the rest of the year.

```dax
Full-Year Outlook = [Actual] + [Forecast (9+3)]
```

**Outlook Variance $**: Full-year outlook minus full-year budget.

```dax
Outlook Variance $ = [Full-Year Outlook] - [Full-Year Budget]
```

**Outlook Variance %**: Outlook variance as a share of the full-year budget.

```dax
Outlook Variance % = DIVIDE([Outlook Variance $], [Full-Year Budget])
```

**Q3 Forecast Made in June**: The 6+6 forecast for July through September 2026.

```dax
Q3 Forecast Made in June =
CALCULATE(
    SUM(fact_forecast[forecast_amount]),
    fact_forecast[version] = "6+6",
    KEEPFILTERS(dim_date[is_closed] = 1)
)
```

**Q3 Actual**: Actuals for the same three months.

```dax
Q3 Actual = CALCULATE([Actual], KEEPFILTERS(dim_date[date] >= DATE(2026, 7, 1)))
```

**Q3 Forecast Miss $**: Actual minus forecast. Positive means spending came in higher than forecast.

```dax
Q3 Forecast Miss $ = [Q3 Actual] - [Q3 Forecast Made in June]
```

**Q3 Forecast Miss %**: Forecast miss as a share of the forecast.

```dax
Q3 Forecast Miss % = DIVIDE([Q3 Forecast Miss $], [Q3 Forecast Made in June])
```

## Revenue

**Revenue**: Actual revenue. Not split by department or category.

```dax
Revenue = SUM(fact_revenue[actual_revenue])
```

**Revenue Budget to Date**: Budgeted revenue for closed months.

```dax
Revenue Budget to Date = CALCULATE(SUM(fact_revenue[budget_revenue]), KEEPFILTERS(dim_date[is_closed] = 1))
```

**Revenue Variance $**: Positive is good here: revenue came in above budget.

```dax
Revenue Variance $ = [Revenue] - [Revenue Budget to Date]
```

**Expense Ratio**: Operating expenses as a share of revenue.

```dax
Expense Ratio = DIVIDE([Actual], [Revenue])
```
