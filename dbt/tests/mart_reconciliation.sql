with source_totals as (
    select count(*) as n,sum(net_micro) as net,sum(profit_micro) as profit from {{ source('freshmart','sales') }}
), fact_totals as (
    select count(*) as n,sum(net_micro) as net,sum(profit_micro) as profit from {{ ref('fct_sales') }}
), daily_totals as (
    select sum(transactions) as n,sum(net_micro) as net,sum(profit_micro) as profit from {{ ref('daily_sales') }}
)
select 'fact or daily totals differ from silver' as failure
from source_totals s,fact_totals f,daily_totals d
where s.n<>f.n or s.net<>f.net or s.profit<>f.profit or s.n<>d.n or s.net<>d.net or s.profit<>d.profit
