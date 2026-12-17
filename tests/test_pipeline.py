"""Contract, failure and accounting behavior, run on SQLite and optional real PostgreSQL."""
import copy
import base64
import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from freshmart.contracts import (ALL_FIELDS, ContractError, apply_corrections, csv_bytes,
                                 generate_rows, money, parse_csv, read_config, sha256)
from freshmart.pipeline import bootstrap, ingest
from freshmart.reporting import freshness, write_csv
from freshmart.source_api import fetch_api, local_api
from freshmart.warehouse import Warehouse


class Behaviors:
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db = Warehouse(Path(cls.temp.name), cls.url)
        cls.db.load_reference()

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.temp.cleanup()

    def setUp(self):
        with self.db.atomic():
            for table in ["sales", "rejects", "raw_records", "runs"]:
                self.db.execute("DELETE FROM " + table)
        self.day = date(2026, 12, 16)
        self.config = read_config()
        self.rows, _ = generate_rows(self.day, count=10)

    def run_rows(self, rows=None, **kwargs):
        return ingest(self.db, csv_bytes(self.rows if rows is None else rows), self.day, **kwargs)

    def test_rerun_does_not_inflate_or_change_timestamps(self):
        first = self.run_rows()
        original = self.db.query("SELECT * FROM sales ORDER BY transaction_id")
        second = self.run_rows()
        self.assertEqual((first["inserted"], second["unchanged"]), (10, 10))
        self.assertEqual(original, self.db.query("SELECT * FROM sales ORDER BY transaction_id"))
        self.assertEqual(second["reconciliation"], "PASS")

    def test_original_bytes_are_durable_in_database_even_on_failure(self):
        rows = copy.deepcopy(self.rows)
        rows[0]["unit_price"] = ""
        rows[1]["unit_price"] = ""
        data = csv_bytes(rows)
        failed = ingest(self.db, data, self.day)
        self.assertEqual(failed["status"], "FAILED")
        saved = self.db.query("SELECT content_base64 FROM raw_files WHERE source_sha=?", (sha256(data),))
        self.assertEqual(base64.b64decode(saved[0]["content_base64"]), data)
        ingest(self.db, data, self.day)
        self.assertEqual(self.db.query("SELECT COUNT(*) AS n FROM raw_files WHERE source_sha=?",(sha256(data),))[0]["n"],1)

    def test_missing_price_quarantine_and_verified_correction(self):
        original = copy.deepcopy(self.rows)
        self.rows[0]["unit_price"] = ""
        source = csv_bytes(self.rows)
        result = self.run_rows()
        self.assertEqual((result["status"], result["inserted"], result["rejected_rows"]), ("WARNING", 9, 1))
        patch = self.db.workspace / "fix.csv"
        write_csv(patch, [{"transaction_id": original[0]["transaction_id"], "unit_price": original[0]["unit_price"]}])
        fixed = ingest(self.db, source, self.day, corrections=patch)
        self.assertEqual((fixed["inserted"], fixed["unchanged"]), (1, 9))
        self.assertTrue((self.db.workspace / "raw" / (sha256(source) + ".csv")).read_bytes() == source)
        self.assertEqual(self.db.query("SELECT COUNT(*) AS n FROM rejects")[0]["n"], 1)

    def test_gate_blocks_whole_batch(self):
        for row in self.rows[:2]:
            row["unit_price"] = ""
        result = self.run_rows()
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(self.db.totals()["transactions"], 0)
        self.assertEqual(self.db.query("SELECT COUNT(*) AS n FROM raw_records")[0]["n"], 10)
        self.assertEqual(self.db.query("SELECT COUNT(*) AS n FROM rejects")[0]["n"], 2)

    def test_atomic_rollback_preserves_preexisting_sales(self):
        self.run_rows()
        before = self.db.query("SELECT * FROM sales ORDER BY transaction_id")
        self.rows[0]["quantity"] = "100"
        self.rows[1]["quantity"] = "101"
        failed = self.run_rows(fault_after=2)
        self.assertEqual(failed["status"], "FAILED")
        self.assertEqual(before, self.db.query("SELECT * FROM sales ORDER BY transaction_id"))
        self.assertEqual(self.db.query("SELECT COUNT(*) AS n FROM runs")[0]["n"], 2)

    def test_update_changes_same_id_without_new_row(self):
        self.run_rows()
        before = self.db.totals()
        original = int(self.rows[0]["quantity"])
        self.rows[0]["quantity"] = str(original + 1)
        result = self.run_rows()
        self.assertEqual((result["updated"], result["unchanged"]), (1, 9))
        self.assertEqual(before["transactions"], self.db.totals()["transactions"])
        self.assertGreater(self.db.totals()["net_micro"], before["net_micro"])

    def test_duplicate_identical_accepts_one(self):
        result = self.run_rows(self.rows + [dict(self.rows[0])])
        self.assertEqual((result["accepted_rows"], result["rejected_rows"]), (10, 1))
        self.assertEqual(self.db.totals()["transactions"], 10)

    def test_duplicate_conflict_quarantines_both(self):
        config = dict(self.config, max_reject_fraction=0.25)
        result = self.run_rows(self.rows + [dict(self.rows[0], quantity="999")], config=config)
        self.assertEqual((result["accepted_rows"], result["rejected_rows"]), (9, 2))
        self.assertEqual(self.db.totals()["transactions"], 9)

    def test_unknown_customer_and_blank_discount_follow_rules(self):
        self.rows[0].update(customer_id="NOT_FOUND", discount="")
        self.assertEqual(self.run_rows()["status"], "SUCCESS")
        row = self.db.query("SELECT * FROM sales WHERE transaction_id=?", (self.rows[0]["transaction_id"],))[0]
        self.assertEqual((row["customer_id"], row["discount_bps"], row["customer_missing_flag"], row["discount_missing_flag"]),
                         ("CUS00000", 0, "Yes", "Yes"))

    def test_invalid_product_fk_is_not_guessed(self):
        self.rows[0]["product_id"] = "UNKNOWN"
        self.assertEqual(self.run_rows()["rejected_rows"], 1)

    def test_bad_numeric_values_rejected(self):
        for field, value in [("quantity", "1.1"), ("quantity", "-1"), ("unit_price", "NaN"),
                             ("unit_price", "Infinity"), ("unit_price", "1.234"),
                             ("discount", "1.1"), ("discount", "0.12345")]:
            with self.subTest(field=field, value=value):
                rows = copy.deepcopy(self.rows)
                rows[0][field] = value
                self.assertEqual(self.run_rows(rows)["rejected_rows"], 1)

    def test_schema_change_needs_explicit_alias(self):
        rows = [{("selling_price" if k == "unit_price" else k): v for k,v in r.items()} for r in self.rows]
        data = csv_bytes(rows, list(rows[0]))
        self.assertEqual(ingest(self.db, data, self.day)["status"], "FAILED")
        config = copy.deepcopy(self.config)
        config["header_aliases"]["selling_price"] = "unit_price"
        self.assertEqual(ingest(self.db, data, self.day, config=config)["inserted"], 10)

    def test_extra_and_duplicate_headers_blocked(self):
        data = csv_bytes(self.rows)
        header, body = data.split(b"\n",1)
        for altered in [header+b",extra\n"+body, header.replace(b"unit_price",b"quantity")+b"\n"+body]:
            self.assertEqual(ingest(self.db, altered, self.day)["status"], "FAILED")
        self.assertEqual(self.db.totals()["transactions"], 0)

    def test_custom_payment_mapping_keeps_eftpos(self):
        config = copy.deepcopy(self.config)
        config["payments"]["Bank transfer"] = "Bank Transfer"
        self.rows[0]["payment_method"] = "Bank transfer"
        self.rows[1]["payment_method"] = "EFTPOS"
        self.assertEqual(self.run_rows(config=config)["status"], "SUCCESS")
        labels = {r["payment_method"] for r in self.db.query("SELECT DISTINCT payment_method FROM sales")}
        self.assertTrue({"Bank Transfer", "EFTPOS"} <= labels)

    def test_late_arrival_window_and_backfill(self):
        self.rows[0]["transaction_date"] = (self.day - timedelta(days=2)).isoformat()
        self.rows[1]["transaction_date"] = (self.day - timedelta(days=8)).isoformat()
        first = self.run_rows()
        self.assertEqual((first["inserted"], first["rejected_rows"]), (9,1))
        self.assertEqual(self.run_rows(backfill=True)["inserted"], 1)

    def test_existing_id_cannot_change_date(self):
        self.run_rows()
        self.rows[0]["transaction_date"] = (self.day - timedelta(days=1)).isoformat()
        result = self.run_rows()
        self.assertEqual((result["updated"], result["rejected_rows"]), (0,1))

    def test_exact_arithmetic_rounds_after_aggregation(self):
        rows = [dict(self.rows[i], quantity="1",unit_price="0.10",discount="0.0500") for i in range(2)]
        result = self.run_rows(rows)
        self.assertEqual(result["accepted_net_micro"], 190000)
        self.assertEqual(money(self.db.totals()["net_micro"]), "0.19")
        self.assertEqual(money(95000), "0.10")  # Per-line rounding would incorrectly yield 0.20.

    def test_freshness_is_computed_for_expected_batch(self):
        self.assertEqual(freshness(self.db,self.day)["status"], "MISSING_BATCH")
        self.run_rows()
        self.assertTrue(freshness(self.db,self.day)["fresh"])
        self.assertFalse(freshness(self.db,self.day+timedelta(days=1))["fresh"])
        self.rows[0]["unit_price"] = ""
        self.rows[1]["unit_price"] = ""
        self.run_rows()
        self.assertFalse(freshness(self.db,self.day)["fresh"])

    def test_paginated_real_http_extraction(self):
        with local_api() as url:
            data = fetch_api(url,self.day,self.db.workspace)
        rows = parse_csv(data,self.config)
        self.assertEqual(len(rows),60)
        self.assertEqual(len(list((self.db.workspace/"raw_api").glob("*.json"))),3)

    def test_baseline_original_totals(self):
        result = bootstrap(self.db)
        self.assertEqual(result["warehouse"], {"transactions":12000,"units":32085,
                                               "net_micro":402858704000,"profit_micro":97510614000})


class SQLiteTests(Behaviors, unittest.TestCase):
    url = None


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL for real PostgreSQL integration tests")
class PostgreSQLTests(Behaviors, unittest.TestCase):
    url = os.getenv("TEST_DATABASE_URL")


if __name__ == "__main__":
    unittest.main()
