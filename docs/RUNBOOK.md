# Morning checks and recovery

Run commands from the project root. Replace `py` with `python3` on Linux/macOS. `DATABASE_URL` selects PostgreSQL; if unset, the selected workspace's SQLite file is used.

## Routine run

```powershell
py run_pipeline.py run --date 2026-12-17
py run_pipeline.py status --date 2026-12-17
```

The default source is a reproducible **synthetic** CSV for that business date. Without `--date`, the date is yesterday in Pacific/Auckland. On Windows, install `tzdata` if that timezone is unavailable, or keep the date explicit.

`run` bootstraps the existing reference dataset once, validates the batch, commits accepted data when the gate passes and publishes reports. SUCCESS exits 0; WARNING exits 0 with rejects clearly reported; FAILED exits 1. `status` exits 1 for a missing, failed or incomplete expected batch. A missing workflow cannot alert on its own; check Actions/morning status or add an independent external monitor when operating this for real.

Check `reports/latest.json`, `morning_report.md`, `run_history.csv` and `rejects.csv`. A successful old date is not proof that yesterday ran. Use `sql/morning_checks.sql` for PostgreSQL investigations.

## Existing file or HTTP source

```powershell
py run_pipeline.py run --file "C:\data\sales_2026-12-17.csv" --date 2026-12-17
```

The sample HTTP server is an actual local API. In one terminal:

```powershell
py run_pipeline.py serve --port 8080
```

In another terminal:

```powershell
py run_pipeline.py run --api-url http://127.0.0.1:8080/sales --date 2026-12-17
```

The client reads 20 records per page, saves every JSON page, checks stable metadata/counts and retries 429/5xx/connection failures at most three times. It does not follow arbitrary next-page URLs. This sample API has no authentication and runs only on loopback; adding a real retailer API requires its own approved authentication and source contract.

## Missing price

Find the transaction ID in `rejects.csv`. Confirm the price in the source system. Create a separate corrections file:

```csv
transaction_id,unit_price
DE20261217-000001,23.68
```

The number above is only an example, not an inferred price for an actual rejected sale. Then:

```powershell
py run_pipeline.py run --file "C:\data\sales_2026-12-17.csv" --date 2026-12-17 --corrections "C:\data\approved_corrections.csv"
```

The source stays unchanged; the exact correction bytes and policy hash are audited. Existing accepted rows remain unchanged, and the corrected row inserts or updates by its key. History keeps the original rejected attempt.

## Schema drift

If upstream confirms `selling_price` was renamed from `unit_price` without a meaning change, use the reviewed example config:

```powershell
py run_pipeline.py run --file "C:\data\renamed_sales.csv" --date 2026-12-17 --config config/schema_alias_example.json
```

Do not alias fields with different meanings simply to make a batch pass.

## Safe replay and missing dates

Rerun the same `run` command for the same source. It does not append duplicates. A later source delta can update a transaction while preserving its original loaded_at timestamp. Deletes are not inferred from missing records.

For a historical file outside the lookback:

```powershell
py run_pipeline.py run --file "C:\data\historical_delta.csv" --date 2026-12-17 --backfill
```

The backfill override is explicit and audited. To fill a missing daily date, run or dispatch that missing date. Repeating only today's date does not generate the missed day's sales.

## Restore source bytes from the database

`freshmart.raw_files` retains original bytes as base64. Select the content by SHA256, decode it in Python with `base64.b64decode`, and verify `hashlib.sha256(data).hexdigest()` equals that SHA before replay. API page manifests list the original page hashes. Local raw files contain the same bytes for easy inspection.

## Failed job

Quality failures keep committed sales unchanged and retain audit evidence. Inspect the latest failed run, fix the specific source/configuration issue and replay. A process killed while status is RUNNING may leave that attempt unfinished; investigate it and rerun. The job must not be treated as fresh merely because earlier sales exist.

The daily GitHub state save runs even after an ingestion failure to preserve its audit, provided restore succeeded. A rejected state push is a real job failure: inspect the newer state and dispatch a new run rather than force-pushing. Keep protected main-branch history intact.

## Reports versus dbt

`run` refreshes SQL-view/CSV outputs. In PostgreSQL, run `py scripts/dbt_build.py` to rebuild dbt marts; the overnight workflow does this automatically after successful ingestion. If dbt fails, the GitHub job is red even when silver ingestion succeeded. The Python morning report describes ingestion freshness, not a separate successful dbt build; check the job and `dbt/target/run_results.json` for gold status.
