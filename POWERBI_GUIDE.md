# Power BI — DAX Measures & Setup Guide

## 1. Connect to PostgreSQL

1. **Get Data → PostgreSQL database**
2. Server: `localhost`, Database: `ecommerce`
3. Import these tables/views:
   - `v_monthly_revenue`
   - `v_category_revenue`
   - `v_category_monthly`
   - `v_cohort_retention`
   - `v_rfm_segment_overview`
   - `v_basket_stats`
   - `v_return_rates`
   - `rfm_segments`
   - `customers`
   - `orders`

---

## 2. DAX Measures

Paste each measure into **Modeling → New Measure**.

### Core KPIs

```dax
Total Revenue =
CALCULATE(
    SUMX(orders, orders[order_total]),
    orders[status] = "completed"
)

Total Orders =
CALCULATE(
    DISTINCTCOUNT(orders[order_id]),
    orders[status] = "completed"
)

Unique Customers =
CALCULATE(
    DISTINCTCOUNT(orders[customer_id]),
    orders[status] = "completed"
)

Avg Order Value =
DIVIDE([Total Revenue], [Total Orders])

Return Rate % =
DIVIDE(
    CALCULATE(COUNTROWS(orders), orders[status] = "returned"),
    COUNTROWS(orders)
) * 100
```

### MoM & YoY Growth

```dax
Revenue MoM % =
VAR CurrentMonth = [Total Revenue]
VAR PrevMonth =
    CALCULATE(
        [Total Revenue],
        DATEADD(v_monthly_revenue[month], -1, MONTH)
    )
RETURN
DIVIDE(CurrentMonth - PrevMonth, PrevMonth) * 100

Revenue YoY % =
VAR CurrentYear = [Total Revenue]
VAR PrevYear =
    CALCULATE(
        [Total Revenue],
        DATEADD(v_monthly_revenue[month], -1, YEAR)
    )
RETURN
DIVIDE(CurrentYear - PrevYear, PrevYear) * 100
```

### RFM Measures

```dax
Champions Revenue =
CALCULATE(
    [Total Revenue],
    rfm_segments[segment_name] = "Champions"
)

Champions % of Revenue =
DIVIDE([Champions Revenue], [Total Revenue]) * 100

At Risk Customers =
CALCULATE(
    DISTINCTCOUNT(rfm_segments[customer_id]),
    rfm_segments[segment_name] = "At Risk"
)
```

### Cohort Retention

```dax
Month 1 Retention % =
CALCULATE(
    AVERAGE(v_cohort_retention[retention_pct]),
    v_cohort_retention[month_number] = 1
)

Month 3 Retention % =
CALCULATE(
    AVERAGE(v_cohort_retention[retention_pct]),
    v_cohort_retention[month_number] = 3
)
```

---

## 3. Suggested Dashboard Pages (10+)

| # | Page | Key Visuals |
|---|------|-------------|
| 1 | **Executive Summary** | KPI cards (Revenue, Orders, AOV, Return Rate), Revenue trend line |
| 2 | **Sales Trends** | Monthly/weekly area chart, YoY bar comparison |
| 3 | **Channel Performance** | Donut + table by channel, AOV per channel |
| 4 | **Category Analysis** | Treemap, bar chart, category trend line |
| 5 | **Product Performance** | Top 20 table, scatter (price vs units sold) |
| 6 | **Cohort Retention** | Matrix heatmap (cohort_month × month_number) |
| 7 | **Basket Analysis** | Histogram of basket value, avg items bar |
| 8 | **RFM Overview** | Donut (customer count), bar (revenue share) |
| 9 | **RFM Deep Dive** | Scatter R vs M, table with all segment metrics |
| 10 | **Customer Demographics** | Map (country), age histogram, gender donut |
| 11 | **Return & Cancellation** | Line chart return rate over time, by channel |

---

## 4. Tips

- Use `v_cohort_retention` as the source for the heatmap matrix — set `cohort_month` as rows, `month_number` as columns, `retention_pct` as values.
- For the RFM scatter, use `rfm_segments` directly: X = `recency_days`, Y = `monetary`, Legend = `segment_name`.
- Add a **Date slicer** on the `month` field from `v_monthly_revenue` as a cross-page filter.
