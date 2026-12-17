-- PostgreSQL: inspect this project's separate schema, never the original retail schema.
SELECT batch_id,batch_date,status,started_at,finished_at
FROM freshmart.runs ORDER BY started_at DESC LIMIT 10;

SELECT batch_id,row_number,transaction_id,reason FROM freshmart.rejects
ORDER BY batch_id,row_number;

SELECT transaction_date,transactions,units,
       ROUND(net_micro::numeric/1000000,2) AS revenue_nzd,
       ROUND(profit_micro::numeric/1000000,2) AS profit_nzd
FROM freshmart.v_daily_sales ORDER BY transaction_date DESC LIMIT 14;

-- Zero rows should be returned. Different runs can legitimately contain the same source record.
SELECT transaction_id,COUNT(*) FROM freshmart.sales GROUP BY transaction_id HAVING COUNT(*)>1;

-- Source acceptance is reconciled to the current fact table in the Python transaction.
SELECT COUNT(*) AS orphaned_products FROM freshmart.sales s
LEFT JOIN freshmart.products p USING(product_id) WHERE p.product_id IS NULL;

-- Daily inventory is not refreshed by sales ingestion. Always display the snapshot date.
SELECT MIN(inventory_date),MAX(inventory_date),COUNT(*) FROM freshmart.v_inventory_latest;
