select *,
       (gross_micro::numeric / 1000000)::numeric(24,6) as gross_nzd,
       (discount_micro::numeric / 1000000)::numeric(24,6) as discount_nzd,
       (net_micro::numeric / 1000000)::numeric(24,6) as net_nzd,
       (cost_micro::numeric / 1000000)::numeric(24,6) as cost_nzd,
       (profit_micro::numeric / 1000000)::numeric(24,6) as profit_nzd
from {{ ref('stg_sales') }}
