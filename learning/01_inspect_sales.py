"""Optional old FreshMart inspection lesson: read a CSV without changing it.

First, run this command from the extracted starter folder:
    py learning/01_inspect_sales.py --file learning/examples/sales_preview.csv

This old inspection utility is separate from the completed run_pipeline.py pipeline.

Uses Python's standard library; no pip install is needed.
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path


# The parent of learning/ is the project root.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FILE = PROJECT_ROOT / "reference" / "Data" / "cleaned_Data" / "sales_clean.csv"

# This is the inspected sales CSV structure in the existing GitHub project.
REQUIRED_COLUMNS = {
    "transaction_id", "transaction_date", "store_id", "customer_id",
    "product_id", "quantity", "unit_price", "discount", "payment_method",
}


def inspect_sales(path):
    """Read the source and return a profile. Do not clean or load records."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        # DictReader turns each CSV record into a dictionary.
        reader = csv.DictReader(handle)
        columns = reader.fieldnames or []
        if len(columns) != len(set(columns)):
            raise ValueError("The CSV has duplicate column headers.")
        missing_columns = sorted(REQUIRED_COLUMNS - set(columns))
        if missing_columns:
            raise ValueError("Missing required columns: " + ", ".join(missing_columns))
        rows = list(reader)

    # Extra values become a None key; missing values become None.
    malformed_rows = [
        position for position, row in enumerate(rows, start=2)
        if None in row or any(value is None for value in row.values())
    ]
    if malformed_rows:
        raise ValueError("CSV field-count mismatch at record numbers: "
                         + ", ".join(map(str, malformed_rows[:10])))

    # Keep IDs as text. A leading zero may be part of a business identifier.
    transaction_ids = [
        row["transaction_id"].strip()
        for row in rows
        if row["transaction_id"].strip()
    ]
    id_counts = Counter(transaction_ids)
    repeated_ids = {
        transaction_id: count
        for transaction_id, count in id_counts.items()
        if count > 1
    }
    payment_counts = Counter(
        row["payment_method"].strip() or "(blank)"
        for row in rows
    )

    return {
        "source_file": str(path),
        "row_count": len(rows),
        "column_count": len(columns),
        "columns": columns,
        "missing_transaction_ids": len(rows) - len(transaction_ids),
        "distinct_nonblank_transaction_ids": len(id_counts),
        "repeated_transaction_ids": repeated_ids,
        "extra_duplicate_rows": sum(count - 1 for count in repeated_ids.values()),
        "payment_method_counts": dict(sorted(payment_counts.items())),
        "sample_record": rows[0] if rows else None,
        "scope": "Inspection only. Prices, discounts, dates and foreign keys are not validated yet.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE)
    args = parser.parse_args()
    if not args.file.is_file():
        parser.exit(
            1,
            "CSV not found: " + str(args.file)
            + "\nOpen the existing FreshMart project folder, or use --file with your CSV path.\n",
        )
    try:
        profile = inspect_sales(args.file)
    except (ValueError, OSError, UnicodeError, csv.Error) as error:
        parser.exit(1, "Could not inspect the CSV: " + str(error) + "\n")
    print(json.dumps(profile, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

