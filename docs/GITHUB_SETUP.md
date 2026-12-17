# Run overnight while the laptop is off

This repository is the dedicated FreshMart data engineering project. The existing Excel/SQL/Power BI repository remains independent. Committing the workflow to the default branch installs the daily schedule. The overnight workflow also runs when its own workflow file is first uploaded or changed, so installation can be verified immediately. Check its Actions result to confirm the first cloud run.

## Default path: synthetic SQLite demo

1. Create an empty repository, for example `FreshMart_Data_Engineering`.
2. Put **all project contents** at its root, including `.github/workflows/`, `reference/`, `freshmart/` and `run_pipeline.py`. Do not upload the ZIP itself or put the entire folder one level too deep.
3. Commit to the default `main` branch. Keep credentials and generated `workspace/` out of the upload.
4. In **Actions**, enable workflows if GitHub asks. Choose **FreshMart validation** and confirm the validation job succeeds. Its disposable test database is separate from its PostgreSQL demo database.
5. Choose **FreshMart overnight → Run workflow**. Leave the batch date blank for yesterday in New Zealand, or enter a specific date.
6. After the job, open its Summary for the morning report. Download the `morning-report-...` artifact for CSV exports and audit files.

No database or Azure secret is needed for this synthetic default. The workflow needs `contents: write` permission to create/update only the `freshmart-demo-state` branch. Organisation policies can override repository workflow permissions; allow this workflow's declared permission if your policy permits it. Do not disable protection on the main branch.

The state branch keeps the SQLite database, original raw files, run history and reporting outputs between temporary GitHub runners. It uses normal fast-forward pushes and refuses a concurrent conflicting save. Job concurrency also prevents overlapping overnight writers. Artifacts are retained 14 days for convenience; the separate branch is the small demo's durable state, not an artifact/cache trick.

Only synthetic demo data belongs in this branch. This design is suitable for a small learning lab. For real or growing workloads use hosted PostgreSQL and a proper object store rather than committing database snapshots to Git.

## Schedule

Cron is `17 14 * * *` in UTC: **03:17 NZDT / 02:17 NZST**. It does not maintain the same local hour across daylight saving. The business date is computed using Pacific/Auckland, independent from the runner's UTC timezone.

Scheduled workflows run from the default branch. GitHub can delay or drop scheduled runs during high load, and can disable schedules for inactive public repositories. Check the expected business date, not just whether an old job once succeeded. If a date was missed, dispatch that date explicitly. Default ingestion is a daily delta and does not automatically fill a whole missing date range.

The source currently generates 60 reproducible synthetic sales for each requested day. Generation fails if an existing dated source would have different bytes; it never silently overwrites a source file.

## Optional hosted PostgreSQL path

Set repository secret `FRESHMART_DATABASE_URL` to the connection URL of a reachable, dedicated PostgreSQL database. Include the provider's SSL settings. The workflow then uses PostgreSQL for durable tables and automatically runs dbt after ingestion. The state branch is skipped in this mode.

A PostgreSQL server on the laptop's `localhost` is not reachable from a GitHub runner. This package does not create a hosted database or claim that one is free. Use an existing suitable account/database if available. The PostgreSQL role needs rights to create `freshmart` and `freshmart_analytics`, or have those schemas prepared and granted by an administrator.

The PostgreSQL mode keeps original CSV bytes, correction/policy bytes, API pages and audit attempts in its `raw_files`/audit tables. Byte content is base64-encoded and keyed by SHA256, so the temporary runner's disk is not its only bronze copy. For growing workloads use Azure Blob (see `AZURE.md`) or another object store rather than keeping large raw files in relational storage; the database backup remains a separate operational responsibility.

## Downloading morning data to Power BI

GitHub does not automatically refresh a desktop PBIX on a switched-off laptop. Download the latest artifact and replace the contents of a stable local export folder, then Refresh in Power BI Desktop. For hosted PostgreSQL connect Power BI to the reporting schema and configure any required gateway/service credentials separately.

Official references:

- https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
- https://docs.github.com/en/actions/security-for-github-actions/security-guides/automatic-token-authentication
