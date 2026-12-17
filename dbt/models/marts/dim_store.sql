select store_id,store_name,city,region,store_size
from {{ source('freshmart', 'stores') }}
