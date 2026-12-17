"""Morning outputs, Power BI CSV exports and independently computed freshness."""
import csv
import json
from datetime import date
from pathlib import Path

from .contracts import money


def write_csv(path, rows):
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        if rows:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        else:
            handle.write("No records\n")


def freshness(db, expected):
    expected = str(expected)
    runs = db.query("SELECT * FROM runs WHERE batch_date=? ORDER BY started_at DESC LIMIT 1", (expected,))
    loaded = db.query("SELECT MAX(transaction_date) AS latest FROM sales")[0]["latest"]
    latest = runs[0] if runs else None
    return dict(expected_batch_date=expected, latest_sale_date=loaded,
                status=(latest["status"] if latest else "MISSING_BATCH"),
                fresh=bool(latest and latest["status"] in ("SUCCESS", "WARNING") and loaded and loaded >= expected))


def publish(db, expected):
    reports, exports = db.workspace / "reports", db.workspace / "exports"
    reports.mkdir(exist_ok=True)
    runs = db.query("SELECT * FROM runs ORDER BY started_at DESC")
    summaries = [json.loads(r["summary_json"]) for r in runs]
    latest = summaries[0] if summaries else {}
    totals = db.totals()
    report = dict(latest_run=latest, freshness=freshness(db, expected),
                  totals=dict(totals, revenue_nzd=money(totals["net_micro"]), profit_nzd=money(totals["profit_micro"])),
                  inventory=dict(snapshot_date=db.query("SELECT MAX(inventory_date) AS d FROM inventory")[0]["d"],
                                 refreshed_from_daily_sales=False))
    (reports / "latest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    history_fields = ["batch_id", "batch_date", "status", "source_rows", "accepted_rows", "rejected_rows",
                      "inserted", "updated", "unchanged", "reconciliation", "started_at", "finished_at"]
    write_csv(reports / "run_history.csv", [{k: r.get(k, "") for k in history_fields} for r in summaries])
    write_csv(reports / "rejects.csv", db.query("SELECT * FROM rejects ORDER BY batch_id,row_number"))
    queries = {
        "fact_sales": "SELECT s.*,st.store_name,p.product_name,p.category FROM sales s JOIN stores st ON s.store_id=st.store_id JOIN products p ON s.product_id=p.product_id ORDER BY s.transaction_date,s.transaction_id",
        "dim_stores": "SELECT * FROM stores ORDER BY store_id",
        "dim_products": "SELECT * FROM products ORDER BY product_id",
        "dim_customers": "SELECT * FROM customers ORDER BY customer_id",
        "daily_sales": "SELECT * FROM v_daily_sales ORDER BY transaction_date",
        "monthly_sales": "SELECT * FROM v_monthly_sales ORDER BY month",
        "store_sales": "SELECT * FROM v_store_sales ORDER BY store_id",
        "product_sales": "SELECT * FROM v_product_sales ORDER BY product_id",
        "inventory_latest": "SELECT * FROM v_inventory_latest ORDER BY store_id,product_id",
    }
    for name, query in queries.items():
        rows = db.query(query)
        for row in rows:
            for field in list(row):
                if field.endswith("_micro"):
                    # Keep exact six decimals in exports; let BI round the aggregate.
                    value = int(row[field])
                    sign = "-" if value < 0 else ""
                    absolute = abs(value)
                    row[field.replace("_micro", "_nzd")] = f"{sign}{absolute // 1000000}.{absolute % 1000000:06}"
        write_csv(exports / (name + ".csv"), rows)
    text = f"""# FreshMart morning report

Expected batch: {expected}  
Freshness: {report['freshness']['status']} / fresh={report['freshness']['fresh']}  
Latest run: {latest.get('status', 'NONE')}  
Sales: {totals['transactions']:,} transactions / {totals['units']:,} units  
Revenue: NZD {money(totals['net_micro'])}  
Profit: NZD {money(totals['profit_micro'])}  
Latest rejected rows: {latest.get('rejected_rows', 0)}

Check `rejects.csv` for quarantine reasons and `run_history.csv` for every attempt.
Inventory is a historical snapshot dated {report['inventory']['snapshot_date']}; daily sales do not update inventory.
This is synthetic portfolio data. Profit uses the saved product cost, excluding tax/freight/operating costs.
"""
    (reports / "morning_report.md").write_text(text, encoding="utf-8")
    return report
