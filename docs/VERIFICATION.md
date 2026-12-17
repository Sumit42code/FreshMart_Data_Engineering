# Verification record — 17 December 2026

The original local evidence is in `examples/completed_run/`. GitHub deployment was subsequently activated and verified on 17 December 2026; actual run links and cloud results are in `LIVE_STATUS.md` and `examples/cloud_verification/results.json`.

| Check | Observed result |
|---|---|
| Python behavior/contract tests | 45 passed, 0 failed, 0 skipped, including both database backends |
| SQLite complete demo | Passed; 12,240 final sales |
| PostgreSQL complete demo | Passed on actual PostgreSQL 16.2; 12,240 final sales |
| dbt build | 11 models built, 21 data tests passed; 32 total successful nodes |
| Source / fact / daily reconciliation | Same 12,240 rows, net 410855344000 micro-NZD, profit 99326194000 micro-NZD |
| Original baseline | 12,000 sales; 32,085 units; revenue NZD 402,858.70; profit NZD 97,510.61 |
| Rerun | 0 inserted, 60 unchanged |
| Missing-price recovery | 1 reject; verified correction loaded it without changing original raw bytes |
| Existing-row correction | 1 updated, no new transaction |
| Schema fault | Failed before sales changes; explicit alias subsequently passed |
| HTTP integration | Actual localhost HTTP, three JSON pages, 60 rows |
| State persistence | Actual local bare-Git remote round trip; stale competing push refused |
| Azure | SDK contract test passed with fake client; no live Azure upload/deployment |

The behavior tests include numeric/FK/date/schema failures, identical/conflicting duplicates, custom payment categories including EFTPOS, bounded HTTP retries, pagination faults, transaction rollback, original-byte recovery from database storage and expected-date freshness.

Initial implementation verification used Python 3.12, psycopg 3.3.10, dbt-core 1.12.8, dbt-postgres 1.11.0, azure-storage-blob 12.31.1 and azure-identity 1.27.1. GitHub CI then passed on Python 3.13.18 and PostgreSQL 17: all 45 Python tests, both full demos and all 21 dbt data tests passed. The owner also reported a successful full demo on Windows Python 3.13.7.

dbt SQL was executed against PostgreSQL, not inferred from successful SQLite tests. Its `run_results.json` summary is included as evidence. The full build log lists all model/test outcomes. The complete project ZIP is also extracted into a clean temporary directory and its default demo is run as a packaging smoke test; the result is recorded alongside these files.

## Remaining activation and operational limits

- GitHub workflows are active on main. The initial daily run and a subsequent replay both succeeded; the replay restored durable state without duplicate sales.
- Hosted PostgreSQL and Azure need account-specific configuration; neither was provisioned.
- The Bicep file is supplied but has not been compiled/deployed against Azure in this session.
- Power BI sources/measures are prepared; the user's existing PBIX and Power BI Service settings were not changed.
- Data is synthetic. Historical inventory stays dated and separate from daily sales.
- The default state branch is for a small synthetic portfolio lab. Production monitoring, backups, stronger access controls and scale testing require additional deployment work.

The successful code/tests make the project reviewable and runnable. They do not establish production deployment or every possible Data Engineer skill.
