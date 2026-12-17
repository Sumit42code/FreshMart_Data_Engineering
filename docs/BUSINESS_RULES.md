# Source contract and business rules

Required columns: `transaction_id, transaction_date, store_id, customer_id, product_id, quantity, unit_price, discount, payment_method`. Three original `*_flag` columns are optional. Unexpected or duplicate headers fail the batch. New headers require a reviewed alias in configuration; the pipeline never guesses a renamed price column.

Input is a **delta** of inserts and corrections. Missing transactions in a later file are not deletions. Transaction IDs are globally unique; reuse on another date is rejected. A run can contain today's batch and sales up to seven days earlier. Historical loads need explicit `--backfill`. Batch date means the requested source business date, not ingestion clock time.

| Check | Rule |
|---|---|
| ID | Nonblank, maximum 80 characters, no control characters |
| Date | Strict YYYY-MM-DD; no future sales relative to the batch date |
| Quantity | Integer 1–10,000 |
| Price | Positive NZD, at most 100,000; no more than two decimal places |
| Discount | Fraction 0–1; no more than four decimal places; blank becomes zero with an audit flag |
| Store/product | Must exist in reference data; unknown IDs quarantined |
| Customer | Blank/unknown maps to approved unknown CUS00000; missing flag Yes |
| Payment | Explicit CSV mapping; unmapped labels quarantined |
| Flags | Yes or No; existing original audit flags preserved |
| Exact duplicate | First row accepted, extra identical row quarantined |
| Conflicting duplicate | Every row sharing the conflicting ID quarantined |
| Empty source | Failed, not marked as a fresh completed day |

Default gate: more than 10% rejects, or zero valid records, fails the whole batch. Exactly 10% rejects permits valid rows and sets WARNING. Invalid rows remain in quarantine even when the gate blocks the load. A business team could require a zero-reject gate by changing the configuration.

There is no hardcoded four-label payment database constraint. The supplied repository snapshot maps to Cash, Credit Card, EFTPOS and Mobile Pay. Add the exact approved fifth label and aliases to `reference/Data/mappings/payment_method_mapping.csv` if the local Excel project has another canonical category. EFTPOS is retained. The test suite verifies an additional mapped category works without a schema change.

Missing prices are never replaced by the product selling price automatically. An approved corrections CSV must identify exactly one source row by transaction ID. Its values should be confirmed from the upstream system or original evidence. In the demo, `source_verified/` is generated before introducing the deliberate fault; that is the evidence for the correction. Corrections do not rewrite the original raw source. Blank patch fields mean no change.

## Exact financial arithmetic

Price is stored as integer cents and discount as integer basis points (0.05 => 500). Calculated amounts use **micro-NZD**, one million units per dollar.

```text
gross_micro    = quantity * unit_price_cents * 10,000
discount_micro = quantity * unit_price_cents * discount_bps
net_micro      = gross_micro - discount_micro
cost_micro     = quantity * purchase_cost_cents * 10,000
profit_micro   = net_micro - cost_micro
```

Do not round each line before summing. The original FreshMart view keeps full precision. For example two net sales of NZD 0.095 total NZD 0.19; rounding each to 0.10 first would incorrectly produce 0.20. Display rounding is half-up after aggregation.

Baseline: 12,000 transactions; 32,085 units; exact net 402858.704000, displayed NZD 402,858.70; exact profit 97510.614000, displayed NZD 97,510.61. Tax, freight and operating expenses are not modelled.

Reconciliation runs before commit: source count = accepted + rejected; expected row-count delta, revenue delta and profit delta must equal warehouse changes. Upserts run under a write lock. Any failure rolls back all accepted sales changes. Reruns preserve `loaded_at` and do not update unchanged records.

Existing historical `price_outlier_flag` is preserved; a Yes flag alone does not reject an originally approved record. This version validates numeric limits, not a statistical price outlier model.
