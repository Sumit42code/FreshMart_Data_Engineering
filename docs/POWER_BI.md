# Connect the engineering outputs to Power BI

The original PBIX has not been edited or published by this package. These are the prepared sources and model setup for its next refresh.

## CSV route

After the demo, use Get Data → Text/CSV and select these files in `workspace/exports/`:

- `fact_sales.csv`: one sale per transaction ID, with exact integer money columns.
- `dim_stores.csv`, `dim_products.csv`, `dim_customers.csv`: reference attributes.
- `inventory_latest.csv`: historical inventory; always show inventory_date.
- `daily_sales.csv`, `monthly_sales.csv`: optional prepared summary tables.

Set transaction_date to Date and quantity / all `*_micro` columns to Whole Number. Keep transaction IDs and reference IDs as Text. Use integer micro columns for measures and set the measure's display format to NZD with two decimal places. Do not cast per-line monetary values to a fixed four-decimal currency type before aggregation.

Relate the three dimension ID columns to the matching fact IDs with one-to-many, single-direction relationships. Add a date table:

```dax
DimDate = CALENDAR(MIN(fact_sales[transaction_date]), MAX(fact_sales[transaction_date]))

Revenue NZD = DIVIDE(SUM(fact_sales[net_micro]), 1000000)
Profit NZD = DIVIDE(SUM(fact_sales[profit_micro]), 1000000)
Units = SUM(fact_sales[quantity])
Transactions = COUNTROWS(fact_sales)
Margin % = DIVIDE([Profit NZD], [Revenue NZD])
```

Mark DimDate as the date table and relate its Date column to the fact transaction date. Use dimension names on slicers. The CSV fact includes name columns for convenience, but do not add redundant relationships based on those names.

A useful page has Revenue, Profit, Margin, Units and Transactions cards; daily revenue line chart; revenue by store; top products; payment-method share; and a clearly dated inventory snapshot. The engineering morning report provides batch/reject/freshness metrics separately, so stale sales are not mistaken for a current operational report.

## PostgreSQL route

Use Get Data → PostgreSQL database. Connect to the dedicated database and import `freshmart_analytics.fct_sales` with the four dbt dimensions. Its amounts include exact micro values and six-decimal NZD values. Apply the same one-to-many model and aggregate-before-rounding measures.

The local Docker host is `localhost:5432`. Hosted PostgreSQL needs its own endpoint, TLS and account credentials. Desktop refresh and Power BI Service scheduled refresh are separate account configuration; the GitHub pipeline alone does not refresh a desktop report while the laptop is off.

Validation target on the original historical date range (through 2026-06-30): Revenue 402858.70; Profit 97510.61; Units 32085; Transactions 12000. With no historical date filter, the completed demo includes generated daily sales and those totals increase.
