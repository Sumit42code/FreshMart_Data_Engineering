# FreshMart NZ — Retail Data Engineering

[![Validation](https://github.com/Sumit42code/FreshMart_Data_Engineering/actions/workflows/ci.yml/badge.svg)](https://github.com/Sumit42code/FreshMart_Data_Engineering/actions/workflows/ci.yml)
[![Overnight](https://github.com/Sumit42code/FreshMart_Data_Engineering/actions/workflows/overnight.yml/badge.svg)](https://github.com/Sumit42code/FreshMart_Data_Engineering/actions/workflows/overnight.yml)

GitHub automation is configured for daily synthetic sales. The schedule is 14:17 UTC (03:17 NZDT / 02:17 NZST); the badges link to actual run results. The small demo warehouse persists on the separate `freshmart-demo-state` branch.

A complete batch pipeline built on Sumit Uniyal's existing Excel, PostgreSQL and Power BI FreshMart project. It preserves the original retail data and adds an HTTP/CSV source, immutable raw history, validation, quarantine, transactional upserts, exact reconciliation, PostgreSQL/dbt models and scheduled GitHub workflows.

Start on Windows:

```powershell
py run_pipeline.py demo --date 2026-12-16
```

Use `python3` instead of `py` on Linux/macOS. The SQLite demo has no third-party dependencies. Open `START_HERE.md` for the single beginner path.

## What is implemented

| Component | Implementation |
|---|---|
| Source integration | Existing 12,000 cleaned transactions and five reference tables; deterministic daily synthetic feed; real localhost HTTP JSON API |
| Bronze | Content-addressed original CSVs, original API pages, policy snapshots and approved correction files |
| Quality | Schema, duplicate, date-window, numeric, payment mapping and FK checks; quarantine with original row and reason |
| Silver | SQLite or PostgreSQL transactions; insert/update/unchanged accounting; stable transaction keys; original load timestamps preserved |
| Recovery | Safe reruns, explicit historical backfills, bounded HTTP retries, correction overlay, failure rollback |
| Accounting | Integer micro-NZD precision and reconciliation to the existing FreshMart baseline |
| Gold | SQL views, CSV exports, 11 dbt models with schema/business/reconciliation tests |
| Operations | Run history, expected-date freshness check, morning report, GitHub job summaries and retained evidence |
| Scheduling | GitHub Actions daily workflow; durable synthetic SQLite state on an isolated branch, or hosted PostgreSQL |
| Optional cloud | Azure Blob immutable-upload adapter, mocked SDK contract test, Bicep storage template |

The GitHub daily schedule has been activated and verified with an initial run and a successful state-restoring replay. See `docs/LIVE_STATUS.md` for actual run links and measured results. The live lab uses persistent SQLite; PostgreSQL/dbt are verified in CI. Hosted PostgreSQL, Azure deployment and Power BI publication remain optional account setup.

## Read next

- `docs/LIVE_STATUS.md` — measured GitHub results and the latest morning report.
- `docs/ARCHITECTURE.md` — data flow, warehouse grain and scope.
- `docs/BUSINESS_RULES.md` — explicit quality and monetary rules.
- `docs/GITHUB_SETUP.md` — daily runs while the laptop is off.
- `docs/POSTGRES_DBT.md` — actual PostgreSQL and dbt path.
- `docs/POWER_BI.md` — connect the new outputs and useful measures.
- `docs/RUNBOOK.md` — morning checks and recovery commands.
- `docs/AZURE.md` — optional cloud archive.
- `docs/VERIFICATION.md` — measured results and limits of testing.
- `docs/PORTFOLIO.md` — explain the work accurately in interviews.

Original reference data: https://github.com/Sumit42code/Retail_Project_Excel_PostgeSQL_BI, commit `30e4ae36e020bff6f0632fd482dd0f63ce290ef3`. Provenance is in `reference/SOURCE_MANIFEST.json`. Existing source SQL is retained for comparison. This project writes a separate `freshmart` schema; it does not modify the old `retail` schema.
