with bounds as (
    select min(transaction_date) as first_day, max(transaction_date) as last_day
    from {{ ref('stg_sales') }}
)
select day::date as date_key, extract(year from day)::integer as year,
       extract(month from day)::integer as month, to_char(day,'YYYY-MM') as year_month,
       extract(isodow from day)::integer as weekday, to_char(day,'Day') as weekday_name
from bounds, lateral generate_series(first_day, last_day, interval '1 day') day
