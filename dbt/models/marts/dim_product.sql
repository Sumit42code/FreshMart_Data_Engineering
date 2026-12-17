select p.product_id,p.product_name,p.category,p.subcategory,p.supplier_id,s.supplier_name,
       p.purchase_cost_cents / 100.0 as purchase_cost_nzd,
       p.selling_price_cents / 100.0 as selling_price_nzd,p.reorder_level
from {{ source('freshmart', 'products') }} p
join {{ source('freshmart', 'suppliers') }} s using(supplier_id)
