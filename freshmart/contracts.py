"""Explicit source contract, exact money arithmetic and deterministic test feed."""
import csv
import hashlib
import io
import json
import random
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["transaction_id", "transaction_date", "store_id", "customer_id",
          "product_id", "quantity", "unit_price", "discount", "payment_method"]
FLAGS = ["customer_missing_flag", "discount_missing_flag", "price_outlier_flag"]
ALL_FIELDS = FIELDS + FLAGS


class ContractError(ValueError):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def money(micro):
    return str((Decimal(int(micro)) / 1000000).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def read_config(path=None):
    path = Path(path or ROOT / "config/pipeline.json").resolve()
    config = json.loads(path.read_text(encoding="utf-8"))
    if not 0 <= config["max_reject_fraction"] < 1:
        raise ContractError("max_reject_fraction must be in [0, 1)")
    if not isinstance(config["lookback_days"], int) or config["lookback_days"] < 0:
        raise ContractError("lookback_days must be a nonnegative integer")
    mapping_path = (path.parent / config["payment_mapping"]).resolve()
    with mapping_path.open(encoding="utf-8-sig", newline="") as handle:
        mapping = {}
        for row in csv.DictReader(handle):
            raw, clean = row["raw_value"].strip(), row["clean_value"].strip()
            if not raw or not clean or (raw in mapping and mapping[raw] != clean):
                raise ContractError("Payment mapping has a blank or conflicting label")
            mapping[raw] = clean
    if not mapping:
        raise ContractError("Payment mapping is empty")
    config["payments"] = mapping
    return config


def decimal_integer(value, scale, field, minimum, maximum=None):
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ContractError(field + ": invalid number") from None
    if not number.is_finite() or number < minimum or (maximum is not None and number > maximum):
        raise ContractError(field + ": out of range")
    scaled = number * scale
    if scaled != scaled.to_integral_value():
        raise ContractError(field + ": excessive decimal places")
    if abs(scaled) > 100000000:
        raise ContractError(field + ": exceeds portfolio contract limit")
    return int(scaled)


def parse_csv(data, config):
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), strict=True)
        original = reader.fieldnames or []
        headers = [config.get("header_aliases", {}).get(h.strip(), h.strip()) for h in original]
        if len(set(headers)) != len(headers):
            raise ContractError("Schema: duplicate column names")
        missing = sorted(set(FIELDS) - set(headers))
        unexpected = sorted(set(headers) - set(ALL_FIELDS))
        if missing or unexpected:
            raise ContractError(f"Schema: missing={missing}; unexpected={unexpected}")
        rows = []
        for row in reader:
            if None in row or any(v is None for v in row.values()):
                raise ContractError("Schema: malformed CSV row width")
            rows.append({headers[i]: row[h].strip() for i, h in enumerate(original)})
        if not rows:
            raise ContractError("Source has no records; no batch will be marked successful")
        return rows
    except (UnicodeError, csv.Error) as error:
        raise ContractError("CSV decoding/parsing failed: " + type(error).__name__) from None


def csv_bytes(rows, fields=ALL_FIELDS):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def normalize(row, refs, config, batch_date, backfill=False):
    row = {k: str(v).strip() for k, v in row.items()}
    result = {k: row.get(k, "") for k in FIELDS[:5]}
    key = result["transaction_id"]
    if not key or len(key) > 80 or any(ord(c) < 32 for c in key):
        raise ContractError("transaction_id: blank or invalid")
    try:
        day = date.fromisoformat(result["transaction_date"])
    except ValueError:
        raise ContractError("transaction_date: expected YYYY-MM-DD") from None
    if day.isoformat() != result["transaction_date"]:
        raise ContractError("transaction_date: expected YYYY-MM-DD")
    if not backfill and not (batch_date - timedelta(days=config["lookback_days"]) <= day <= batch_date):
        raise ContractError("transaction_date: outside permitted batch lookback")
    for field, table in [("store_id", "stores"), ("product_id", "products")]:
        if result[field] not in refs[table]:
            raise ContractError(field + ": unknown foreign key")
    customer_missing = not result["customer_id"] or result["customer_id"] not in refs["customers"]
    if customer_missing:
        result["customer_id"] = "CUS00000"
    result["quantity"] = decimal_integer(row.get("quantity", ""), 1, "quantity", 1, 10000)
    result["unit_price_cents"] = decimal_integer(row.get("unit_price", ""), 100, "unit_price", Decimal("0.01"), Decimal("100000"))
    discount_missing = not row.get("discount", "")
    result["discount_bps"] = decimal_integer(row.get("discount") or "0", 10000, "discount", 0, 1)
    payment = row.get("payment_method", "")
    if payment not in config["payments"]:
        raise ContractError("payment_method: unmapped label")
    result["payment_method"] = config["payments"][payment]
    for flag in FLAGS:
        value = row.get(flag) or "No"
        if value not in ("Yes", "No"):
            raise ContractError(flag + ": expected Yes/No")
        result[flag] = value
    if customer_missing:
        result["customer_missing_flag"] = "Yes"
    if discount_missing:
        result["discount_missing_flag"] = "Yes"
    # Original precision: no rounding at transaction level.
    result["gross_micro"] = result["quantity"] * result["unit_price_cents"] * 10000
    result["discount_micro"] = result["quantity"] * result["unit_price_cents"] * result["discount_bps"]
    result["net_micro"] = result["gross_micro"] - result["discount_micro"]
    result["row_hash"] = sha256(canonical(result).encode("utf-8"))
    return result


def classify(rows, refs, config, batch_date, existing, backfill=False):
    groups = {}
    for index, row in enumerate(rows, 1):
        groups.setdefault(row.get("transaction_id", "").strip(), []).append((index, row))
    accepted, rejects = [], []
    for key, members in groups.items():
        # Conflicts are ambiguous: quarantine the entire group.
        conflict = len({canonical(r) for _, r in members}) > 1
        for position, (index, row) in enumerate(members):
            try:
                if len(members) > 1 and conflict:
                    raise ContractError("transaction_id: conflicting duplicate in batch")
                if position:
                    raise ContractError("transaction_id: identical extra duplicate")
                clean = normalize(row, refs, config, batch_date, backfill)
                prior = existing.get(key)
                if prior and prior["transaction_date"] != clean["transaction_date"]:
                    raise ContractError("transaction_id: cannot move an existing ID to another date")
                accepted.append((index, clean))
            except ContractError as error:
                rejects.append({"row_number": index, "transaction_id": key,
                                "reason": str(error), "payload": row})
    assert len(rows) == len(accepted) + len(rejects)
    return accepted, rejects


def apply_corrections(rows, path):
    if not path:
        return rows
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "transaction_id" not in reader.fieldnames:
            raise ContractError("Corrections require transaction_id")
        if set(reader.fieldnames) - set(ALL_FIELDS):
            raise ContractError("Corrections contain an unknown field")
        corrections = list(reader)
    counts = Counter(r.get("transaction_id", "") for r in rows)
    seen, patches = set(), {}
    for correction in corrections:
        key = correction["transaction_id"].strip()
        if not key or key in seen or counts[key] != 1:
            raise ContractError("Correction ID must identify exactly one source record")
        seen.add(key)
        patches[key] = {k: v.strip() for k, v in correction.items()
                        if k != "transaction_id" and v is not None and v.strip()}
    return [dict(r, **patches.get(r["transaction_id"], {})) for r in rows]


def generate_rows(day, scenario="clean", count=60):
    source = ROOT / "reference/Data/cleaned_Data"
    def read(name):
        with (source / (name + "_clean.csv")).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    products, stores, customers = read("products"), read("stores"), read("customers")
    rng = random.Random(day.toordinal())
    rows = []
    payments = ["Cash", "Credit Card", "EFTPOS", "Mobile Pay"]
    for i in range(count):
        product = rng.choice(products)
        rows.append(dict(zip(ALL_FIELDS, [f"DE{day:%Y%m%d}-{i+1:06}", day.isoformat(),
            rng.choice(stores)["store_id"], rng.choice(customers)["customer_id"],
            product["product_id"], str(rng.randint(1, 5)), product["selling_price"],
            rng.choice(["0.0000", "0.0500", "0.1000"]), rng.choice(payments), "No", "No", "No"])))
    verified = [dict(r) for r in rows]
    if scenario == "missing_price":
        rows[0]["unit_price"] = ""
    elif scenario == "unknown_payment":
        rows[0]["payment_method"] = "UNAPPROVED"
    elif scenario == "identical_duplicate":
        rows.append(dict(rows[0]))
    elif scenario == "conflicting_duplicate":
        rows.append(dict(rows[0], quantity="999"))
    elif scenario == "invalid_fk":
        rows[0]["product_id"] = "MISSING_PRODUCT"
    elif scenario == "invalid_discount":
        rows[0]["discount"] = "1.2"
    elif scenario == "late_arrival":
        rows[0]["transaction_date"] = (day - timedelta(days=2)).isoformat()
    elif scenario not in ("clean", "schema_change"):
        raise ContractError("Unknown generator scenario")
    if scenario == "schema_change":
        rows = [{("selling_price" if k == "unit_price" else k): v for k, v in r.items()} for r in rows]
    return rows, verified
