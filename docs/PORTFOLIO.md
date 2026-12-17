# Describe the project accurately

Use these points after you have run and understood the relevant path. Do not present account configuration that has not been completed as a live deployment.

## Project explanation

“I extended my FreshMart retail analytics project into an audited batch data pipeline. It starts with my existing 12,000 sales and reference tables. New synthetic daily sales arrive through CSV or a paginated HTTP API. Python saves the original source, validates the data, quarantines invalid rows and loads valid transactions into a warehouse. Reruns do not duplicate sales, and corrections update the same transaction. I reconcile row counts and financial totals before committing, then prepare reporting outputs with SQL and dbt.”

## Evidence you can show

| Question | Evidence |
|---|---|
| How do you avoid duplicates? | Same source replay: zero inserts, unchanged rows; transaction_id primary key and row hash |
| What happens with bad data? | Reject record, reason, source row and batch audit; quality gate |
| Can you recover a missing price? | Verified correction overlay with raw SHA unchanged |
| What if a column is renamed? | Failed schema check, preserved sales, explicit reviewed alias |
| How do you know revenue is correct? | Original baseline and integer reconciliation, including a per-line-rounding counterexample |
| Is it a real API call? | Actual local HTTP extraction, three pages, page hashes and retry/count checks |
| What if a load crashes? | Transaction rollback test after multiple changed records; failed audit remains |
| How does it run with the laptop off? | Supplied GitHub schedule and durable state design; show a real Actions run after activation |
| What cloud work did you do? | Azure adapter and infrastructure template; say “implemented, not deployed” until verified live |

## CV wording

“Extended a retail analytics project into a Python/SQL batch pipeline using 12,000 historical transactions, source validation, rejected-row quarantine, idempotent upserts and exact financial reconciliation; added PostgreSQL/dbt reporting models and tested GitHub state-persistence logic.”

After GitHub activation, you can add: “Scheduled daily synthetic ingestion through GitHub Actions with morning quality reports.” After an actual Azure deployment, describe the specific tested cloud components.

## Skills covered and remaining gaps

This demonstrates Python integration, SQL, relational modelling, batch ETL/ELT, data contracts, quality rules, reconciliation, idempotence, transactional recovery, Git, dbt and scheduling configuration. It adds practical backend examples to the Excel/Power BI work you already have.

It does not prove every Data Engineer requirement. Distributed compute, Spark, Kafka, CDC, SCD2, large-scale tuning, enterprise cloud operations, team delivery and production experience require additional work. No project guarantees a graduate role; focus on explaining your decisions and showing measured behavior.
