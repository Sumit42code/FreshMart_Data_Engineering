select
    transaction_id, transaction_date::date as transaction_date,
    store_id, customer_id, product_id, quantity, unit_price_cents, discount_bps,
    payment_method, customer_missing_flag, discount_missing_flag, price_outlier_flag,
    gross_micro, discount_micro, net_micro, cost_micro, profit_micro,
    purchase_cost_cents, source_batch_id, loaded_at::timestamptz as loaded_at,
    updated_at::timestamptz as updated_at
from {{ source('freshmart', 'sales') }}
