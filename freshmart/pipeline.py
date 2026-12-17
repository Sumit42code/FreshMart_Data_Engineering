"""Audited ingestion: bronze source, quarantine, atomic silver upserts, reconciliation."""
import json
import uuid
from datetime import date
from pathlib import Path

from .contracts import (ROOT, ContractError, apply_corrections, canonical,
                        classify, parse_csv, read_config, sha256)
from .warehouse import utc_now


def immutable_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as handle:
            handle.write(data)
    except FileExistsError:
        if path.read_bytes() != data:
            raise ContractError("Immutable source path already contains different bytes") from None
    return path


def ingest(db, data, batch_date, config=None, corrections=None, backfill=False,
           run_id=None, fault_after=None):
    """fault_after is a test hook proving all accepted writes roll back on failure."""
    config = config or read_config()
    batch_date = date.fromisoformat(str(batch_date))
    batch_id = run_id or uuid.uuid4().hex
    digest = sha256(data)
    raw_path = Path("raw") / (digest + ".csv")
    immutable_write(db.workspace / raw_path, data)
    db.archive_bytes(data)
    correction_digest = None
    if corrections:
        correction_data = Path(corrections).read_bytes()
        correction_digest = sha256(correction_data)
        immutable_write(db.workspace / "corrections" / (correction_digest + ".csv"), correction_data)
        db.archive_bytes(correction_data)
    summary = dict(batch_id=batch_id, batch_date=batch_date.isoformat(), status="RUNNING",
                   source_sha256=digest, corrections_sha256=correction_digest,
                   config_sha256=sha256(canonical(config).encode()), backfill=backfill,
                   source_rows=0, accepted_rows=0, rejected_rows=0,
                   inserted=0, updated=0, unchanged=0, accepted_net_micro=0,
                   reconciliation="NOT_RUN", started_at=utc_now())
    immutable_write(db.workspace / "policies" / (summary["config_sha256"] + ".json"),
                    (canonical(config) + "\n").encode())
    db.archive_bytes((canonical(config) + "\n").encode(), "application/json")
    db.insert("runs", dict(batch_id=batch_id, batch_date=batch_date.isoformat(),
                          started_at=summary["started_at"], finished_at=None, status="RUNNING",
                          source_sha=digest, source_path=raw_path.as_posix(), summary_json=canonical(summary)))
    try:
        # The cloud archive is optional; when enabled, its failure blocks the load.
        from .storage import archive_if_configured
        summary["archive"] = archive_if_configured(data, digest, batch_date)
        raw_rows = parse_csv(data, config)
        summary["source_rows"] = len(raw_rows)
        with db.atomic():
            db.many("INSERT INTO raw_records(batch_id,row_number,payload) VALUES(?,?,?)",
                    [(batch_id, i, canonical(r)) for i, r in enumerate(raw_rows, 1)])
        rows = apply_corrections(raw_rows, corrections)
        with db.atomic():
            existing = {r["transaction_id"]: r for r in db.query("SELECT * FROM sales")}
            refs = db.refs()
            accepted, rejects = classify(rows, refs, config, batch_date, existing, backfill)
            summary.update(accepted_rows=len(accepted), rejected_rows=len(rejects))
            db.many("INSERT INTO rejects(batch_id,row_number,transaction_id,reason,payload) VALUES(?,?,?,?,?)",
                    [(batch_id, r["row_number"], r["transaction_id"], r["reason"], canonical(r["payload"])) for r in rejects])
            if not accepted or len(rejects) / len(rows) > config["max_reject_fraction"]:
                summary.update(status="FAILED", message="Quality gate: reject fraction exceeded or no valid records")
            else:
                before = db.totals()
                expected_delta_net = expected_delta_profit = 0
                expected_count = before["transactions"]
                for position, (_, clean) in enumerate(accepted, 1):
                    prior = existing.get(clean["transaction_id"])
                    if prior and prior["row_hash"] == clean["row_hash"]:
                        summary["unchanged"] += 1
                    else:
                        # Preserve the original cost snapshot when correcting the same product.
                        cost = (prior["purchase_cost_cents"] if prior and prior["product_id"] == clean["product_id"]
                                else refs["products"][clean["product_id"]]["purchase_cost_cents"])
                        cost_micro = clean["quantity"] * cost * 10000
                        record = dict(clean, purchase_cost_cents=cost, cost_micro=cost_micro,
                                      profit_micro=clean["net_micro"] - cost_micro, source_batch_id=batch_id,
                                      loaded_at=prior["loaded_at"] if prior else utc_now(), updated_at=utc_now())
                        keys = list(record)
                        assignments = ",".join(f"{k}=excluded.{k}" for k in keys if k != "transaction_id")
                        db.execute(f"INSERT INTO sales({','.join(keys)}) VALUES({','.join('?' for _ in keys)}) "
                                   "ON CONFLICT(transaction_id) DO UPDATE SET " + assignments,
                                   tuple(record[k] for k in keys))
                        summary["updated" if prior else "inserted"] += 1
                        expected_count += int(prior is None)
                        expected_delta_net += record["net_micro"] - (prior["net_micro"] if prior else 0)
                        expected_delta_profit += record["profit_micro"] - (prior["profit_micro"] if prior else 0)
                    summary["accepted_net_micro"] += clean["net_micro"]
                    if fault_after is not None and position == fault_after:
                        raise RuntimeError("Injected atomic rollback check")
                after = db.totals()
                reconciled = (after["transactions"] == expected_count
                              and after["net_micro"] == before["net_micro"] + expected_delta_net
                              and after["profit_micro"] == before["profit_micro"] + expected_delta_profit
                              and summary["source_rows"] == len(accepted) + len(rejects))
                if not reconciled:
                    raise RuntimeError("Reconciliation failed")
                if run_id == "bootstrap-v1" and after != {"transactions":12000,"units":32085,
                                                          "net_micro":402858704000,"profit_micro":97510614000}:
                    raise ContractError("Reference baseline failed exact reconciliation")
                summary.update(status="WARNING" if rejects else "SUCCESS", reconciliation="PASS",
                               message="Accepted records committed; rejected records quarantined" if rejects else "Batch committed")
            _finish(db, summary)
    except Exception as error:
        # Keep source and audit data; the sales transaction has already rolled back.
        summary.update(status="FAILED", inserted=0, updated=0, unchanged=0,
                       reconciliation="NOT_COMMITTED", failure_type=type(error).__name__,
                       message=str(error) if isinstance(error, ContractError) else "Load failed; inspect failure_type and audit records")
        with db.atomic():
            _finish(db, summary)
    return summary


def _finish(db, summary):
    summary["finished_at"] = utc_now()
    summary["warehouse"] = db.totals()
    db.execute("UPDATE runs SET status=?,finished_at=?,summary_json=? WHERE batch_id=?",
               (summary["status"], summary["finished_at"], canonical(summary), summary["batch_id"]))


def bootstrap(db):
    prior = db.query("SELECT status,summary_json FROM runs WHERE batch_id='bootstrap-v1'")
    if prior:
        if prior[0]["status"] != "SUCCESS":
            raise ContractError("Bootstrap previously failed; use a fresh workspace/database for this snapshot")
        return json.loads(prior[0]["summary_json"])
    db.load_reference()
    result = ingest(db, (ROOT / "reference/Data/cleaned_Data/sales_clean.csv").read_bytes(),
                    date(2026, 6, 30), backfill=True, run_id="bootstrap-v1")
    expected = {"transactions": 12000, "units": 32085, "net_micro": 402858704000, "profit_micro": 97510614000}
    if result["status"] != "SUCCESS" or db.totals() != expected:
        raise ContractError("Reference baseline failed reconciliation; stop before daily ingestion")
    return result
