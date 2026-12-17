# GitHub verification — 17 December 2026

The daily synthetic pipeline is active in this repository. It runs on GitHub, so the laptop can be switched off. Schedule: 14:17 UTC, or 03:17 NZDT / 02:17 NZST. GitHub can delay scheduled jobs.

## Observed cloud results

| Check | Actual result |
|---|---|
| First daily ingestion | SUCCESS; 60 inserted; 0 rejected |
| Same job replay on a fresh runner | SUCCESS; prior state restored; 0 inserted, 0 updated, 60 unchanged |
| Persisted warehouse | 12,060 sales, 32,249 units |
| Revenue / profit | NZD 404,740.54 / NZD 97,925.34; unchanged after replay |
| Requested business date | 2026-12-16, freshness true |
| GitHub CI | SUCCESS on Python 3.13.18 and PostgreSQL 17 |
| Python tests | 45 passed |
| dbt | 11 models built; 21 data tests passed |

[Validation run](https://github.com/Sumit42code/FreshMart_Data_Engineering/actions/runs/49982674843) · [Daily run and replay](https://github.com/Sumit42code/FreshMart_Data_Engineering/actions/runs/49982674862) · [Latest morning report](https://github.com/Sumit42code/FreshMart_Data_Engineering/blob/freshmart-demo-state/state/reports/morning_report.md)

Exact observed metadata is in `examples/cloud_verification/results.json`. The latest database, raw history and reports are kept on `freshmart-demo-state`, independently from the main source-code branch.

The cloud daily warehouse starts with the original 12,000 sales plus one daily batch of 60. The local fault-scenario demo has four generated days and finishes at 12,240; these are separate workspaces, so their totals intentionally differ.

## Current operating mode

The live daily job uses persistent SQLite for this small synthetic lab. PostgreSQL and dbt run against a disposable database in CI; a hosted PostgreSQL database has not been provisioned. Azure is optional and is not deployed. Power BI outputs are exported, but the existing desktop PBIX is not automatically refreshed by GitHub.

To use hosted PostgreSQL for the daily job, configure `FRESHMART_DATABASE_URL` with a reachable dedicated database and the provider's TLS settings. That switches daily ingestion to PostgreSQL and enables its dbt build step. The current SQLite mode needs no database credentials.
