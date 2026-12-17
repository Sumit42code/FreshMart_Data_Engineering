select s.store_id,d.store_name,d.region,count(*) as transactions,sum(quantity) as units,
       sum(net_micro) as net_micro,sum(profit_micro) as profit_micro,
       round(sum(net_nzd),2) as revenue_nzd,round(sum(profit_nzd),2) as profit_nzd
from {{ ref('fct_sales') }} s join {{ ref('dim_store') }} d using(store_id)
group by s.store_id,d.store_name,d.region
