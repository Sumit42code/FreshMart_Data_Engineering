# PostgreSQL and dbt

The simple first demo uses SQLite. This guide is the optional full PostgreSQL backend of the **same pipeline**, with dbt reporting models.

## Local Windows setup

Use an existing dedicated PostgreSQL database, or install Docker Desktop and run the supplied container. In PowerShell, from the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:POSTGRES_PASSWORD = 'choose-a-local-password'
docker compose up -d
$env:DATABASE_URL = "postgresql://freshmart:$($env:POSTGRES_PASSWORD)@localhost:5432/freshmart?sslmode=disable"
.\.venv\Scripts\python.exe run_pipeline.py demo --date 2026-12-16 --workspace postgres-workspace
.\.venv\Scripts\python.exe scripts/dbt_build.py
```

Use a URL-safe local password for this example; percent-encode reserved characters in a database URL. `.env.example` is a reference template: Python does not automatically read `.env`. The commands above set the variables explicitly. Real credentials stay out of Git. `sslmode=disable` is only for the local loopback development container; use the hosted provider's required TLS settings remotely.

Docker binds only to 127.0.0.1. Its named volume retains the database after a container restart. `docker compose down` stops containers; deleting the named volume would remove the database, so it is not part of routine setup.

Do not run the fixed demo inside a database already containing unrelated daily test sales: its final 12,240 count assumes the supplied reference plus four demo dates. Normal recurring `run` commands can use their own persistent workspace/database after the demo is understood.

## Schemas

`freshmart` contains reference, raw audit, quarantine and clean sales tables. `freshmart_analytics` contains dbt reporting relations. The old `retail` schema is not altered.

Models: `stg_sales`, five star-schema relations (`fct_sales`, `dim_date`, `dim_store`, `dim_product`, `dim_customer`), and `daily_sales`, `monthly_sales`, `store_sales`, `product_sales`, `inventory_latest`. That is **11 models** in total. The exact observed build count is in `VERIFICATION.md`; the manifest is the authority.

`scripts/dbt_build.py` reads `DATABASE_URL`, sets the environment-driven profile and executes `dbt build`. No package download is needed for dbt project macros. `dbt build` tests uniqueness, required keys, relationships, sales equations and silver/fact/daily total reconciliation. A successful Python ingestion does not mean dbt was run; use the supplied wrapper to build the PostgreSQL gold tables.

Gold tables are rebuilt each run, suitable for this small dataset. They are not configured as dbt incremental models. Silver sales ingestion is incremental and idempotent. `monthly_sales` compares to the previous **observed** month; this deliberately avoids claiming complete data for missing months between the historical snapshot and generated dates.

## Validation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

This checks SQLite and skips PostgreSQL cases if `TEST_DATABASE_URL` is absent. To verify the real PostgreSQL cases, set `TEST_DATABASE_URL` to a disposable test database, then rerun. These integration cases clear the `freshmart` test tables; use a separate test database. Azure SDK contract tests are skipped unless `requirements-azure.txt` is installed.

GitHub CI supplies a disposable PostgreSQL service and runs both backends, the demos and dbt tests. CI is supplied configuration; remote results will exist after the files are committed and the workflow is run.

Official references:

- https://www.psycopg.org/psycopg3/docs/basic/install.html
- https://docs.getdbt.com/docs/core/connect-data-platform/postgres-setup
