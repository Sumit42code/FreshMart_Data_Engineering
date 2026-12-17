select transaction_id from {{ ref('fct_sales') }}
where quantity<=0 or unit_price_cents<=0 or discount_bps not between 0 and 10000
   or net_micro<>gross_micro-discount_micro or profit_micro<>net_micro-cost_micro
   or gross_micro<>quantity::bigint*unit_price_cents*10000
   or discount_micro<>quantity::bigint*unit_price_cents*discount_bps
   or cost_micro<>quantity::bigint*purchase_cost_cents*10000
