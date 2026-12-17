"""Shared SQLite/PostgreSQL warehouse with transactional writes."""
import base64
import csv
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .contracts import ROOT, ContractError, canonical, decimal_integer, sha256


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


SCHEMA = """
CREATE TABLE IF NOT EXISTS suppliers (
 supplier_id TEXT PRIMARY KEY, supplier_name TEXT NOT NULL, supplier_country TEXT NOT NULL,
 average_delivery_days INTEGER NOT NULL, delivery_days_imputed_flag TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stores (
 store_id TEXT PRIMARY KEY, store_name TEXT NOT NULL, city TEXT NOT NULL,
 region TEXT NOT NULL, store_size TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS customers (
 customer_id TEXT PRIMARY KEY, customer_name TEXT NOT NULL, age_group TEXT NOT NULL,
 city TEXT NOT NULL, loyalty_member TEXT NOT NULL, registration_date TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products (
 product_id TEXT PRIMARY KEY, product_name TEXT NOT NULL, category TEXT NOT NULL,
 subcategory TEXT NOT NULL, supplier_id TEXT NOT NULL REFERENCES suppliers(supplier_id),
 purchase_cost_cents BIGINT NOT NULL CHECK(purchase_cost_cents>=0),
 selling_price_cents BIGINT NOT NULL CHECK(selling_price_cents>0),
 reorder_level INTEGER NOT NULL, cost_imputed_flag TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inventory (
 inventory_id TEXT PRIMARY KEY, inventory_date TEXT NOT NULL,
 store_id TEXT NOT NULL REFERENCES stores(store_id), product_id TEXT NOT NULL REFERENCES products(product_id),
 opening_stock INTEGER NOT NULL, stock_received INTEGER NOT NULL, units_sold INTEGER NOT NULL,
 closing_stock INTEGER NOT NULL, stock_received_imputed_flag TEXT NOT NULL,
 closing_stock_corrected_flag TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
 batch_id TEXT PRIMARY KEY, batch_date TEXT NOT NULL, started_at TEXT NOT NULL,
 finished_at TEXT, status TEXT NOT NULL, source_sha TEXT NOT NULL, source_path TEXT NOT NULL,
 summary_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS raw_files (
 source_sha TEXT PRIMARY KEY, media_type TEXT NOT NULL, content_base64 TEXT NOT NULL,
 acquired_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS raw_records (
 batch_id TEXT NOT NULL REFERENCES runs(batch_id), row_number INTEGER NOT NULL,
 payload TEXT NOT NULL, PRIMARY KEY(batch_id,row_number));
CREATE TABLE IF NOT EXISTS rejects (
 batch_id TEXT NOT NULL REFERENCES runs(batch_id), row_number INTEGER NOT NULL,
 transaction_id TEXT NOT NULL, reason TEXT NOT NULL, payload TEXT NOT NULL,
 PRIMARY KEY(batch_id,row_number));
CREATE TABLE IF NOT EXISTS sales (
 transaction_id TEXT PRIMARY KEY, transaction_date TEXT NOT NULL,
 store_id TEXT NOT NULL REFERENCES stores(store_id), customer_id TEXT NOT NULL REFERENCES customers(customer_id),
 product_id TEXT NOT NULL REFERENCES products(product_id), quantity INTEGER NOT NULL CHECK(quantity>0),
 unit_price_cents BIGINT NOT NULL CHECK(unit_price_cents>0),
 discount_bps INTEGER NOT NULL CHECK(discount_bps BETWEEN 0 AND 10000), payment_method TEXT NOT NULL,
 customer_missing_flag TEXT NOT NULL CHECK(customer_missing_flag IN ('Yes','No')),
 discount_missing_flag TEXT NOT NULL CHECK(discount_missing_flag IN ('Yes','No')),
 price_outlier_flag TEXT NOT NULL CHECK(price_outlier_flag IN ('Yes','No')),
 gross_micro BIGINT NOT NULL, discount_micro BIGINT NOT NULL, net_micro BIGINT NOT NULL,
 purchase_cost_cents BIGINT NOT NULL, cost_micro BIGINT NOT NULL, profit_micro BIGINT NOT NULL,
 row_hash TEXT NOT NULL, source_batch_id TEXT NOT NULL REFERENCES runs(batch_id),
 loaded_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS sales_date_idx ON sales(transaction_date);
CREATE INDEX IF NOT EXISTS sales_product_idx ON sales(product_id);
CREATE INDEX IF NOT EXISTS runs_date_idx ON runs(batch_date);
CREATE VIEW IF NOT EXISTS v_daily_sales AS
 SELECT transaction_date, COUNT(*) AS transactions, SUM(quantity) AS units,
 SUM(gross_micro) AS gross_micro, SUM(discount_micro) AS discount_micro,
 SUM(net_micro) AS net_micro, SUM(cost_micro) AS cost_micro, SUM(profit_micro) AS profit_micro
 FROM sales GROUP BY transaction_date;
CREATE VIEW IF NOT EXISTS v_monthly_sales AS
 SELECT SUBSTR(transaction_date,1,7) AS month, COUNT(*) AS transactions, SUM(quantity) AS units,
 SUM(net_micro) AS net_micro, SUM(profit_micro) AS profit_micro
 FROM sales GROUP BY SUBSTR(transaction_date,1,7);
CREATE VIEW IF NOT EXISTS v_store_sales AS
 SELECT s.store_id,d.store_name,d.region,COUNT(*) AS transactions,SUM(s.quantity) AS units,
 SUM(s.net_micro) AS net_micro,SUM(s.profit_micro) AS profit_micro
 FROM sales s JOIN stores d ON s.store_id=d.store_id GROUP BY s.store_id,d.store_name,d.region;
CREATE VIEW IF NOT EXISTS v_product_sales AS
 SELECT s.product_id,p.product_name,p.category,SUM(s.quantity) AS units,
 SUM(s.net_micro) AS net_micro,SUM(s.profit_micro) AS profit_micro
 FROM sales s JOIN products p ON s.product_id=p.product_id GROUP BY s.product_id,p.product_name,p.category;
CREATE VIEW IF NOT EXISTS v_inventory_latest AS
 SELECT i.* FROM inventory i WHERE i.inventory_date=(SELECT MAX(inventory_date) FROM inventory);
"""


class Warehouse:
    def __init__(self, workspace, database_url=None):
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.postgres = bool(database_url)
        if self.postgres:
            import psycopg
            from psycopg.rows import dict_row
            self.connection = psycopg.connect(database_url, autocommit=True, row_factory=dict_row, connect_timeout=15)
            self.connection.execute("CREATE SCHEMA IF NOT EXISTS freshmart")
            self.connection.execute("SET search_path TO freshmart,public")
        else:
            self.connection = sqlite3.connect(self.workspace / "warehouse.sqlite", isolation_level=None, timeout=60)
            self.connection.row_factory = sqlite3.Row
            self.connection.execute("PRAGMA foreign_keys=ON")
            self.connection.execute("PRAGMA journal_mode=DELETE")
        for statement in SCHEMA.split(";"):
            if statement.strip():
                if self.postgres:
                    statement = statement.replace("CREATE VIEW IF NOT EXISTS", "CREATE OR REPLACE VIEW")
                self.execute(statement)

    def execute(self, sql, params=()):
        return self.connection.execute(sql.replace("?", "%s") if self.postgres else sql, params)

    def many(self, sql, params):
        with self.connection.cursor() if self.postgres else _cursor(self.connection) as cursor:
            cursor.executemany(sql.replace("?", "%s") if self.postgres else sql, params)

    def query(self, sql, params=()):
        return [dict(row) for row in self.execute(sql, params).fetchall()]

    @contextmanager
    def atomic(self):
        if self.postgres:
            with self.connection.transaction():
                # Serializes portfolio writers including different workflow runs.
                self.execute("SELECT pg_advisory_xact_lock(70420261217)")
                yield
        else:
            self.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self.connection.rollback()
                raise
            else:
                self.connection.commit()

    def insert(self, table, row, ignore=False):
        keys = list(row)
        suffix = " ON CONFLICT DO NOTHING" if ignore else ""
        self.execute(f"INSERT INTO {table} ({','.join(keys)}) VALUES ({','.join('?' for _ in keys)})" + suffix,
                     tuple(row[k] for k in keys))

    def refs(self):
        return {name: {r[key]: r for r in self.query("SELECT * FROM " + name)}
                for name, key in [("products", "product_id"), ("stores", "store_id"), ("customers", "customer_id")]}

    def archive_bytes(self, data, media_type="text/csv"):
        digest = sha256(data)
        self.insert("raw_files", dict(source_sha=digest, media_type=media_type,
                    content_base64=base64.b64encode(data).decode("ascii"), acquired_at=utc_now()), ignore=True)
        return digest

    def load_reference(self):
        with self.atomic():
            for name in ["suppliers", "stores", "customers", "products", "inventory"]:
                with (ROOT / "reference/Data/cleaned_Data" / (name + "_clean.csv")).open(encoding="utf-8-sig", newline="") as handle:
                    for row in csv.DictReader(handle):
                        if name == "products":
                            row["purchase_cost_cents"] = decimal_integer(row.pop("purchase_cost"),100,"purchase_cost",0)
                            row["selling_price_cents"] = decimal_integer(row.pop("selling_price"),100,"selling_price",0)
                        if name == "suppliers":
                            row["average_delivery_days"] = int(row["average_delivery_days"])
                        for field in ["reorder_level", "opening_stock", "stock_received", "units_sold", "closing_stock"]:
                            if field in row:
                                row[field] = int(row[field])
                        self.insert(name, row, ignore=True)
        # This snapshot is immutable. Refreshes require an explicit reviewed dimension migration.

    def totals(self):
        row = self.query("SELECT COUNT(*) AS transactions,COALESCE(SUM(quantity),0) AS units,"
                         "COALESCE(SUM(net_micro),0) AS net_micro,COALESCE(SUM(profit_micro),0) AS profit_micro FROM sales")[0]
        # PostgreSQL SUM(bigint) returns numeric/Decimal; these exact values are integers.
        return {key: int(value) for key, value in row.items()}

    def close(self):
        self.connection.close()


@contextmanager
def _cursor(connection):
    cursor = connection.cursor()
    try:
        yield cursor
    finally:
        cursor.close()
