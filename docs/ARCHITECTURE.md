# Architecture and boundaries

The source is a simulated retail sales system. The reference dataset comes from the existing FreshMart project, and generated dates add new sales using valid reference IDs. No live customer or supermarket system is connected.

```mermaid
flowchart TD
    S["CSV or paginated JSON API"] --> B["Immutable raw archive"]
    B --> V["Contract and quality checks"]
    V -->|"invalid rows"| Q["Quarantine and run audit"]
    V -->|"gate passes"| W["Atomic sales upserts"]
    W --> R["Exact reconciliation"]
    R --> G["SQL and dbt marts"]
    G --> O["Morning report and Power BI outputs"]
    V -->|"gate fails"| Q
```

Bronze is `workspace/raw/`, `raw_api/`, policy/correction archives and `raw_records`. Raw acquisition bytes are immutable by SHA256. Silver is the `sales` table plus reference tables. Gold is SQL reporting views or PostgreSQL dbt tables, with CSV exports for local Power BI.

## Database model

| Table | Grain / key | Purpose |
|---|---|---|
| suppliers | supplier_id | Original supplier attributes |
| stores | store_id | Eight original stores |
| customers | customer_id | Original customers, including CUS00000 |
| products | product_id | Current reference attributes and purchase cost |
| inventory | inventory_id | Original historical store/product snapshots |
| sales | transaction_id | One product sale per ID, matching the original data contract |
| runs | batch_id | Every ingestion attempt, including failed attempts |
| raw_files | source_sha | Original bytes as base64, retained even on hosted-runner disk loss |
| raw_records | batch_id + row_number | Original parsed source row |
| rejects | batch_id + row_number | Invalid row, reason and payload |

The dbt star schema has `fct_sales`, `dim_date`, `dim_product`, `dim_store` and `dim_customer`. Natural business keys are used intentionally. This is not a multi-product basket model. A future source with order lines needs `(order_id, line_id)` and an explicit migration.

Reference dimensions are an immutable seed snapshot in this version. `load_reference` inserts missing IDs and does not silently overwrite existing ones. This is not SCD Type 2. Product cost is copied onto a sale when first inserted; corrections for the same product keep that cost. If the product ID is corrected, the selected product's current reference cost is used.

## Persistent execution

Local SQLite uses a disk database. Local Docker PostgreSQL uses a named volume. A GitHub runner is temporary: the default synthetic demo restores/saves its complete small state on `freshmart-demo-state`, a separate branch with normal fast-forward writes. Hosted PostgreSQL is the persistent production-style option; report artifacts alone are not the database.

PostgreSQL writers use a transaction-level advisory lock. SQLite uses `BEGIN IMMEDIATE`. Every accepted batch commits as one transaction after quality gating. Raw acquisition history is retained independently so a failed batch remains inspectable.

## Deliberate scope

This is a small batch engineering portfolio, with a full rebuild of dbt reporting tables. It does not demonstrate distributed Spark workloads, Kafka streaming, CDC from a live database, SCD2, enterprise access controls, a deployed orchestrator or high availability. It demonstrates useful graduate foundations without claiming those additional skills.

Inventory remains the original historical snapshot. New synthetic sales do not decrement stock, create replenishments or claim current stock accuracy. The morning report and inventory exports explicitly expose the snapshot date.
