select s.product_id,d.product_name,d.category,sum(quantity) as units,
       sum(net_micro) as net_micro,sum(profit_micro) as profit_micro,
       round(sum(net_nzd),2) as revenue_nzd,round(sum(profit_nzd),2) as profit_nzd
from {{ ref('fct_sales') }} s join {{ ref('dim_product') }} d using(product_id)
group by s.product_id,d.product_name,d.category
