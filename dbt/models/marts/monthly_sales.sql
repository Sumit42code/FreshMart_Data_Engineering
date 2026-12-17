with totals as (
    select date_trunc('month',transaction_date)::date as month,
           count(*) as transactions,sum(quantity) as units,
           sum(net_nzd) as exact_revenue_nzd,sum(profit_nzd) as exact_profit_nzd
    from {{ ref('fct_sales') }} group by 1
), compared as (
    select *,lag(exact_revenue_nzd) over(order by month) as previous_observed_month_revenue
    from totals
)
select *,round(exact_revenue_nzd,2) as revenue_nzd,
       round(exact_profit_nzd,2) as profit_nzd,
       round(100*(exact_revenue_nzd-previous_observed_month_revenue)
                   /nullif(previous_observed_month_revenue,0),2) as change_from_previous_observed_month_pct
from compared
