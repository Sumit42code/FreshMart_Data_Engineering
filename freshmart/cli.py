"""One entry point for local demo, scheduled batches and morning checks."""
import argparse
import json
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from .contracts import (ALL_FIELDS, ROOT, ContractError, csv_bytes, generate_rows,
                        money, read_config, sha256)
from .pipeline import bootstrap, immutable_write, ingest
from .reporting import freshness, publish, write_csv
from .source_api import fetch_api, local_api
from .warehouse import Warehouse, utc_now


def yesterday_nz():
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        return datetime.now(ZoneInfo("Pacific/Auckland")).date() - timedelta(days=1)
    except ZoneInfoNotFoundError:
        raise ContractError("Timezone database missing: use --date YYYY-MM-DD or install tzdata") from None


def generate_files(workspace, day, scenario="clean"):
    rows, verified = generate_rows(day, scenario)
    path = workspace / "incoming" / (str(day) + ".csv")
    fields = list(rows[0])
    # Existing dated sources are never silently replaced by a changed scenario.
    immutable_write(path, csv_bytes(rows, fields))
    immutable_write(workspace / "source_verified" / (str(day) + ".csv"), csv_bytes(verified))
    return path


def acquisition_failure(db, day, error):
    import uuid
    run_id, now = uuid.uuid4().hex, utc_now()
    summary = dict(batch_id=run_id, batch_date=str(day), status="FAILED", started_at=now,
                   finished_at=now, source_rows=0, accepted_rows=0, rejected_rows=0,
                   inserted=0, updated=0, unchanged=0, reconciliation="NOT_RUN",
                   failure_type=type(error).__name__, message="Source acquisition failed; no sales committed")
    db.insert("runs", dict(batch_id=run_id, batch_date=str(day), status="FAILED", started_at=now,
                          finished_at=now, source_sha="", source_path="", summary_json=json.dumps(summary)))
    return summary


def demo(db, final_day):
    if final_day <= date(2026, 7, 3):
        raise ContractError("Demo date must be after 2026-07-03, beyond the reference sales range")
    baseline = bootstrap(db)
    events = []

    def record(label, result):
        fields = ["status", "inserted", "updated", "unchanged", "rejected_rows", "reconciliation"]
        event = dict(step=label, **{k: result[k] for k in fields})
        events.append(event)
        print(f"{label}: {result['status']} | new={result['inserted']} updated={result['updated']} "
              f"unchanged={result['unchanged']} rejects={result['rejected_rows']}")
        return result

    d1, d2, d3 = [final_day - timedelta(days=i) for i in (3, 2, 1)]
    clean = generate_files(db.workspace, d1).read_bytes()
    record("1. CSV ingestion", ingest(db, clean, d1))
    record("2. Safe rerun", ingest(db, clean, d1))
    broken_path = generate_files(db.workspace, d2, "missing_price")
    before_sha = sha256(broken_path.read_bytes())
    record("3. Missing price quarantined", ingest(db, broken_path.read_bytes(), d2))
    _, verified = generate_rows(d2)
    correction = db.workspace / "approved_corrections" / (str(d2) + ".csv")
    write_csv(correction, [{"transaction_id": verified[0]["transaction_id"], "unit_price": verified[0]["unit_price"]}])
    record("4. Verified source correction", ingest(db, broken_path.read_bytes(), d2, corrections=correction))
    original_rows, _ = generate_rows(d1)
    adjustment = db.workspace / "approved_corrections" / (str(d1) + ".csv")
    write_csv(adjustment, [{"transaction_id": original_rows[0]["transaction_id"],
                           "quantity": str(int(original_rows[0]["quantity"]) + 1)}])
    record("5. Existing transaction update", ingest(db, clean, d1, corrections=adjustment))
    with local_api() as url:
        data = fetch_api(url, d3, db.workspace, archive=db.archive_bytes)
    record("6. Paginated JSON API", ingest(db, data, d3))
    drift_path = generate_files(db.workspace, final_day, "schema_change")
    before_failed = db.totals()
    failed = record("7. Schema change blocked", ingest(db, drift_path.read_bytes(), final_day))
    if failed["status"] != "FAILED" or db.totals() != before_failed:
        raise RuntimeError("Demo schema safety check failed")
    config = read_config()
    config["header_aliases"]["selling_price"] = "unit_price"
    record("8. Reviewed schema alias", ingest(db, drift_path.read_bytes(), final_day, config=config))
    report = publish(db, final_day)
    checks = dict(raw_source_unchanged=before_sha == sha256(broken_path.read_bytes()),
                  schema_failure_preserved_sales=True, final_sales_count=report["totals"]["transactions"],
                  expected_sales_count=12240, fresh=report["freshness"]["fresh"],
                  original_revenue_nzd=money(baseline["warehouse"]["net_micro"]),
                  original_profit_nzd=money(baseline["warehouse"]["profit_micro"]))
    if checks["final_sales_count"] != 12240 or not checks["raw_source_unchanged"] or not checks["fresh"]:
        raise RuntimeError("Demo reconciliation failed; use a dedicated fresh demo workspace")
    result = dict(steps=events, checks=checks, synthetic_data=True,
                  note="Azure is optional; GitHub schedule starts only after repository activation")
    (db.workspace / "reports/demo_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def parser():
    p = argparse.ArgumentParser(description="FreshMart complete graduate data engineering pipeline")
    commands = p.add_subparsers(dest="command", required=True)
    for name in ("demo", "run", "bootstrap", "status", "export", "generate", "serve"):
        sub = commands.add_parser(name)
        sub.add_argument("--workspace", type=Path, default=ROOT / "workspace")
        sub.add_argument("--date", type=date.fromisoformat)
        if name == "run":
            source = sub.add_mutually_exclusive_group()
            source.add_argument("--file", type=Path)
            source.add_argument("--api-url")
            sub.add_argument("--config", type=Path)
            sub.add_argument("--corrections", type=Path)
            sub.add_argument("--backfill", action="store_true", help="Explicit historical load bypassing the seven-day window")
        if name == "generate":
            sub.add_argument("--scenario", default="clean", choices=["clean", "missing_price", "unknown_payment",
                "identical_duplicate", "conflicting_duplicate", "invalid_fk", "invalid_discount", "late_arrival", "schema_change"])
        if name == "serve":
            sub.add_argument("--port", type=int, default=8080)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    day = args.date or (date(2026, 12, 16) if args.command == "demo" else yesterday_nz())
    if args.command == "generate":
        print(generate_files(args.workspace.resolve(), day, args.scenario))
        return 0
    if args.command == "serve":
        import threading
        with local_api(args.port) as url:
            print(f"Synthetic API running: {url}?date={day}&page=1&page_size=20", flush=True)
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass
        return 0
    db = Warehouse(args.workspace, os.getenv("DATABASE_URL") or None)
    try:
        if args.command == "status":
            status = freshness(db, day)
            print(json.dumps(status, indent=2))
            return 0 if status["fresh"] else 1
        if args.command == "export":
            print(json.dumps(publish(db, day), indent=2))
            return 0
        if args.command == "demo":
            result = demo(db, day)
            print(json.dumps(result["checks"], indent=2))
            print("Open: " + str(db.workspace / "reports/morning_report.md"))
            return 0
        initial = bootstrap(db)
        if args.command == "bootstrap":
            print(json.dumps(initial, indent=2))
            publish(db, day)
            return 0
        try:
            config = read_config(args.config)
            if args.file:
                data = args.file.read_bytes()
            elif args.api_url:
                data = fetch_api(args.api_url, day, db.workspace, archive=db.archive_bytes)
            else:
                data = generate_files(db.workspace, day).read_bytes()
            result = ingest(db, data, day, config=config, corrections=args.corrections, backfill=args.backfill)
        except Exception as error:
            result = acquisition_failure(db, day, error)
        publish(db, day)
        print(json.dumps(result, indent=2))
        return 1 if result["status"] == "FAILED" else 0
    finally:
        db.close()
