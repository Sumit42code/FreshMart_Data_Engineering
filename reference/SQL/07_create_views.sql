-- VIEW 1: DETAILED SALES FACT VIEW

/*
Purpose:
Create a Power BI-ready Sales fact table containing calculated
revenue, cost and profit fields.

The view keeps the dimension keys:
- store_id
- customer_id
- product_id

These keys will be connected to the dimension tables in Power BI.
*/

CREATE OR REPLACE VIEW retail.vw_sales_fact AS

SELECT
    s.transaction_id,
    s.transaction_date,
    s.store_id,
    s.customer_id,
    s.product_id,
    s.quantity,
    s.unit_price,
    s.discount,
    s.payment_method,

    -- Revenue before discount.
    s.quantity * s.unit_price AS gross_revenue,

    -- Monetary value of the discount.
    s.quantity * s.unit_price * s.discount AS discount_amount,

    -- Revenue after discount.
    s.quantity
        * s.unit_price
        * (1 - s.discount) AS net_revenue,

    -- Cost of the units sold.
    s.quantity * p.purchase_cost AS total_cost,

    -- Profit after discount and product cost.
    s.quantity
        * (
            s.unit_price * (1 - s.discount)
            - p.purchase_cost
        ) AS profit,

    -- Transaction-level profit margin.
    CASE
        WHEN s.quantity
            * s.unit_price
            * (1 - s.discount) = 0
        THEN NULL

        ELSE
            (
                s.quantity
                * (
                    s.unit_price * (1 - s.discount)
                    - p.purchase_cost
                )
            )
            /
            (
                s.quantity
                * s.unit_price
                * (1 - s.discount)
            )
            * 100
    END AS profit_margin_percentage,

    -- Data-cleaning audit fields.
    s.customer_missing_flag,
    s.discount_missing_flag,
    s.price_outlier_flag

FROM retail.sales AS s

INNER JOIN retail.products AS p
    ON s.product_id = p.product_id;

--Validate the Sales fact view
SELECT *
FROM retail.vw_sales_fact
LIMIT 20;

--Check the row
SELECT COUNT(*) AS view_rows
FROM retail.vw_sales_fact;
--Compare it with the original Sales table:
SELECT
    (SELECT COUNT(*) FROM retail.sales) AS sales_table_rows,
    (SELECT COUNT(*) FROM retail.vw_sales_fact) AS sales_view_rows;

-- VIEW 2: MONTHLY SALES PERFORMANCE
/*
Purpose:
Provide monthly KPIs for sales-trend analysis in Power BI.
*/

CREATE OR REPLACE VIEW retail.vw_monthly_performance AS

SELECT
    DATE_TRUNC(
        'month',
        transaction_date
    )::DATE AS sales_month,

    EXTRACT(
        YEAR FROM transaction_date
    )::INTEGER AS sales_year,

    EXTRACT(
        MONTH FROM transaction_date
    )::INTEGER AS sales_month_number,

    TO_CHAR(
        transaction_date,
        'Month'
    ) AS sales_month_name,

    COUNT(
        DISTINCT transaction_id
    ) AS total_transactions,

    SUM(
        quantity
    ) AS total_units_sold,

    SUM(
        gross_revenue
    ) AS gross_revenue,

    SUM(
        discount_amount
    ) AS discount_amount,

    SUM(
        net_revenue
    ) AS net_revenue,

    SUM(
        total_cost
    ) AS total_cost,

    SUM(
        profit
    ) AS profit,

    CASE
        WHEN SUM(net_revenue) = 0
        THEN NULL

        ELSE
            SUM(profit)
            / SUM(net_revenue)
            * 100
    END AS profit_margin_percentage

FROM retail.vw_sales_fact

GROUP BY
    DATE_TRUNC(
        'month',
        transaction_date
    ),
    EXTRACT(
        YEAR FROM transaction_date
    ),
    EXTRACT(
        MONTH FROM transaction_date
    ),
    TO_CHAR(
        transaction_date,
        'Month'
    );

SELECT *
FROM retail.vw_monthly_performance
ORDER BY sales_month;

--Create the Store performance view
-- VIEW 3: STORE PERFORMANCE
/*
Purpose:
Summarise revenue, profit and transaction performance for each store.
*/

CREATE OR REPLACE VIEW retail.vw_store_performance AS

SELECT
    st.store_id,
    st.store_name,
    st.city,
    st.region,
    st.store_size,

    COUNT(
        DISTINCT sf.transaction_id
    ) AS total_transactions,

    SUM(
        sf.quantity
    ) AS total_units_sold,

    SUM(
        sf.net_revenue
    ) AS net_revenue,

    SUM(
        sf.total_cost
    ) AS total_cost,

    SUM(
        sf.profit
    ) AS profit,

    CASE
        WHEN SUM(sf.net_revenue) = 0
        THEN NULL

        ELSE
            SUM(sf.profit)
            / SUM(sf.net_revenue)
            * 100
    END AS profit_margin_percentage,

    CASE
        WHEN COUNT(DISTINCT sf.transaction_id) = 0
        THEN NULL

        ELSE
            SUM(sf.net_revenue)
            / COUNT(DISTINCT sf.transaction_id)
    END AS average_transaction_value

FROM retail.stores AS st

LEFT JOIN retail.vw_sales_fact AS sf
    ON st.store_id = sf.store_id

GROUP BY
    st.store_id,
    st.store_name,
    st.city,
    st.region,
    st.store_size;

SELECT *
FROM retail.vw_store_performance
ORDER BY net_revenue DESC;


-- VIEW 4: PRODUCT PERFORMANCE
/*
Purpose:
Summarise product-level sales, revenue and profitability.
*/

CREATE OR REPLACE VIEW retail.vw_product_performance AS

SELECT
    p.product_id,
    p.product_name,
    p.category,
    p.subcategory,
    p.supplier_id,
    p.purchase_cost,
    p.selling_price,
    p.reorder_level,

    COUNT(
        DISTINCT sf.transaction_id
    ) AS total_transactions,

    SUM(
        sf.quantity
    ) AS total_units_sold,

    SUM(
        sf.net_revenue
    ) AS net_revenue,

    SUM(
        sf.total_cost
    ) AS total_cost,

    SUM(
        sf.profit
    ) AS profit,

    CASE
        WHEN SUM(sf.net_revenue) = 0
        THEN NULL

        ELSE
            SUM(sf.profit)
            / SUM(sf.net_revenue)
            * 100
    END AS profit_margin_percentage,

    AVG(
        sf.discount
    ) AS average_discount

FROM retail.products AS p

LEFT JOIN retail.vw_sales_fact AS sf
    ON p.product_id = sf.product_id

GROUP BY
    p.product_id,
    p.product_name,
    p.category,
    p.subcategory,
    p.supplier_id,
    p.purchase_cost,
    p.selling_price,
    p.reorder_level;

SELECT *
FROM retail.vw_product_performance
ORDER BY net_revenue DESC
LIMIT 20;


-- VIEW 5: CUSTOMER PERFORMANCE
/*
Purpose:
Summarise customer spending and transaction behaviour.

CUS00000 remains in the view so that all Sales records are preserved.
It can be excluded from customer-specific Power BI visuals.
*/

CREATE OR REPLACE VIEW retail.vw_customer_performance AS

SELECT
    c.customer_id,
    c.customer_name,
    c.age_group,
    c.city,
    c.loyalty_member,
    c.registration_date,

    COUNT(
        DISTINCT sf.transaction_id
    ) AS total_transactions,

    SUM(
        sf.quantity
    ) AS total_units_purchased,

    SUM(
        sf.net_revenue
    ) AS total_spending,

    CASE
        WHEN COUNT(DISTINCT sf.transaction_id) = 0
        THEN NULL

        ELSE
            SUM(sf.net_revenue)
            / COUNT(DISTINCT sf.transaction_id)
    END AS average_transaction_value,

    MIN(
        sf.transaction_date
    ) AS first_purchase_date,

    MAX(
        sf.transaction_date
    ) AS last_purchase_date,

    CASE
        WHEN COUNT(DISTINCT sf.transaction_id) > 1
        THEN TRUE
        ELSE FALSE
    END AS repeat_customer

FROM retail.customers AS c

LEFT JOIN retail.vw_sales_fact AS sf
    ON c.customer_id = sf.customer_id

GROUP BY
    c.customer_id,
    c.customer_name,
    c.age_group,
    c.city,
    c.loyalty_member,
    c.registration_date;

SELECT *
FROM retail.vw_customer_performance
WHERE customer_id <> 'CUS00000'
ORDER BY total_spending DESC
LIMIT 20;


-- VIEW 6: LATEST INVENTORY POSITION
/*
Purpose:
Return the latest Inventory record for every Store and Product.

ROW_NUMBER ranks Inventory records from newest to oldest inside each
store-product combination.
*/

CREATE OR REPLACE VIEW retail.vw_latest_inventory AS

WITH ranked_inventory AS (
    SELECT
        i.*,

        ROW_NUMBER() OVER (
            PARTITION BY
                i.store_id,
                i.product_id
            ORDER BY
                i.inventory_date DESC,
                i.inventory_id DESC
        ) AS inventory_rank

    FROM retail.inventory AS i
)

SELECT
    ri.inventory_id,
    ri.inventory_date,
    ri.store_id,
    st.store_name,
    st.city AS store_city,
    st.region,
    ri.product_id,
    p.product_name,
    p.category,
    p.subcategory,
    p.supplier_id,
    ri.opening_stock,
    ri.stock_received,
    ri.units_sold,
    ri.closing_stock,
    p.reorder_level,

    -- Units required to reach the reorder level.
    GREATEST(
        p.reorder_level - ri.closing_stock,
        0
    ) AS stock_shortfall,

    CASE
        WHEN ri.closing_stock = 0
        THEN 'Out of Stock'

        WHEN ri.closing_stock <= p.reorder_level
        THEN 'Reorder Now'

        ELSE 'Sufficient Stock'
    END AS inventory_status,

    ri.stock_received_imputed_flag,
    ri.closing_stock_corrected_flag

FROM ranked_inventory AS ri

INNER JOIN retail.products AS p
    ON ri.product_id = p.product_id

INNER JOIN retail.stores AS st
    ON ri.store_id = st.store_id

WHERE
    ri.inventory_rank = 1;

SELECT COUNT(*) AS latest_inventory_rows
FROM retail.vw_latest_inventory;

--Check inventory status totals:

SELECT
    inventory_status,
    COUNT(*) AS product_store_records
FROM retail.vw_latest_inventory
GROUP BY inventory_status
ORDER BY product_store_records DESC;


-- VIEW 7: SUPPLIER PERFORMANCE
/*
Purpose:
Combine supplier information with product coverage, Sales performance
and current low-stock exposure.
*/

CREATE OR REPLACE VIEW retail.vw_supplier_performance AS

WITH supplier_products AS (
    SELECT
        supplier_id,
        COUNT(*) AS products_supplied,
        AVG(purchase_cost) AS average_purchase_cost
    FROM retail.products
    GROUP BY supplier_id
),

supplier_sales AS (
    SELECT
        p.supplier_id,
        SUM(sf.net_revenue) AS product_revenue,
        SUM(sf.profit) AS product_profit
    FROM retail.vw_sales_fact AS sf
    INNER JOIN retail.products AS p
        ON sf.product_id = p.product_id
    GROUP BY p.supplier_id
),

supplier_inventory AS (
    SELECT
        p.supplier_id,

        COUNT(
            DISTINCT CASE
                WHEN li.inventory_status IN (
                    'Out of Stock',
                    'Reorder Now'
                )
                THEN li.product_id
            END
        ) AS products_requiring_attention

    FROM retail.vw_latest_inventory AS li

    INNER JOIN retail.products AS p
        ON li.product_id = p.product_id

    GROUP BY
        p.supplier_id
)

SELECT
    s.supplier_id,
    s.supplier_name,
    s.supplier_country,
    s.average_delivery_days,

    COALESCE(
        sp.products_supplied,
        0
    ) AS products_supplied,

    sp.average_purchase_cost,

    COALESCE(
        ss.product_revenue,
        0
    ) AS product_revenue,

    COALESCE(
        ss.product_profit,
        0
    ) AS product_profit,

    COALESCE(
        si.products_requiring_attention,
        0
    ) AS products_requiring_attention

FROM retail.suppliers AS s

LEFT JOIN supplier_products AS sp
    ON s.supplier_id = sp.supplier_id

LEFT JOIN supplier_sales AS ss
    ON s.supplier_id = ss.supplier_id

LEFT JOIN supplier_inventory AS si
    ON s.supplier_id = si.supplier_id;

SELECT *
FROM retail.vw_supplier_performance
ORDER BY average_delivery_days DESC;
