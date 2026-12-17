select customer_id,customer_name,age_group,city,loyalty_member,
       nullif(registration_date,'')::date as registration_date
from {{ source('freshmart', 'customers') }}
