-- =====================================================================
-- load_data.sql
-- Bulk-loads customers.csv, products.csv, and sales.csv into the tables
-- created by create_tables.sql, using server-side COPY for speed.
--
-- Run from the project root, e.g.:
--   psql -d sql_optimization_demo \
--        -v customers_csv="$(pwd)/dataset/customers.csv" \
--        -v products_csv="$(pwd)/dataset/products.csv" \
--        -v sales_csv="$(pwd)/dataset/sales.csv" \
--        -f sql/load_data.sql
--
-- Paths must be ABSOLUTE (COPY runs on the server process, not the psql
-- client, so relative paths resolve against the server's working
-- directory, not yours).
-- =====================================================================

\timing on

TRUNCATE TABLE sales, products, customers;

COPY customers (customer_id, name, city, state, join_date)
FROM :'customers_csv'
WITH (FORMAT csv, HEADER true);

COPY products (product_id, product_name, category, price)
FROM :'products_csv'
WITH (FORMAT csv, HEADER true);

COPY sales (sale_id, customer_id, product_id, order_date, quantity, sales_amount)
FROM :'sales_csv'
WITH (FORMAT csv, HEADER true);

-- Fresh statistics so the planner has accurate row/distinct estimates
-- before we run any baseline queries.
VACUUM ANALYZE customers;
VACUUM ANALYZE products;
VACUUM ANALYZE sales;

SELECT 'customers' AS table_name, COUNT(*) FROM customers
UNION ALL
SELECT 'products', COUNT(*) FROM products
UNION ALL
SELECT 'sales', COUNT(*) FROM sales;
