-- Historical inventory, intentionally independent from daily synthetic sales.
select i.*,i.inventory_date::date as snapshot_date,
       greatest(p.reorder_level-i.closing_stock,0) as units_below_reorder_level
from {{ source('freshmart', 'inventory') }} i
join {{ source('freshmart', 'products') }} p using(product_id)
where i.inventory_date=(select max(inventory_date) from {{ source('freshmart', 'inventory') }})
