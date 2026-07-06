-- =====================================================================
-- explain_plans.sql
-- Convenience file for exploring execution plans manually in
-- psql / pgAdmin / DBeaver. Each scenario is wrapped in
-- EXPLAIN (ANALYZE, BUFFERS) so you can see actual row counts, timing,
-- and buffer hits/reads alongside the chosen plan.
--
-- The automated before/after numbers used in the README and report are
-- captured by scripts/run_benchmarks.py, which runs these same query
-- pairs against a clean ("no indexes") baseline and then again after
-- sql/indexes.sql has been applied.
-- =====================================================================

-- ---- Scenario 1: point lookup on Sales.CustomerID --------------------
-- Look for: Seq Scan (before) vs Index Scan on idx_sales_customer (after)
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales WHERE customer_id = 25000;

-- ---- Scenario 2: date filter ------------------------------------------
-- Look for: Seq Scan with a Filter (before, function on the column
-- makes it non-sargable) vs Index Scan / Bitmap Index Scan on
-- idx_sales_orderdate using a plain range predicate (after)
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales WHERE EXTRACT(YEAR FROM order_date) = 2024;

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales WHERE order_date BETWEEN '2024-01-01' AND '2024-12-31';

-- ---- Scenario 3: SELECT * vs targeted columns -------------------------
-- Look for: lower "width" and less I/O reported for the narrower query
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales;

EXPLAIN (ANALYZE, BUFFERS)
SELECT customer_id, sales_amount FROM sales;

-- ---- Scenario 4: JOIN column pruning -----------------------------------
-- Look for: same join strategy (Hash Join), but less data materialized
-- and returned to the client in the "after" plan
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales s
JOIN customers c ON s.customer_id = c.customer_id
JOIN products p ON s.product_id = p.product_id;

-- ---- Scenario 5: GROUP BY with/without a supporting index --------------
EXPLAIN (ANALYZE, BUFFERS)
SELECT customer_id, SUM(sales_amount) FROM sales GROUP BY customer_id;

-- ---- Scenario 6: composite index for multi-column filter ---------------
-- Look for: Seq Scan / single-column Index Scan + Filter (before) vs
-- Index Scan on idx_sales_customer_orderdate (after)
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales WHERE customer_id = 100 AND order_date > '2025-01-01';

-- ---- Scenario 7: ORDER BY + LIMIT (pagination) satisfied by an index ----
-- Look for: top-N heapsort over a Seq Scan (before) vs Index Scan that
-- stops after 100 rows (after)
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales ORDER BY order_date DESC LIMIT 100;

-- ---- Scenario 8: LIKE pattern sargability --------------------------------
-- Look for: Seq Scan (before, leading wildcard) vs Index Scan on
-- idx_customers_name (after, trailing wildcard only)
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM customers WHERE name LIKE '%John%';

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM customers WHERE name LIKE 'John%';

-- ---- Scenario 9: window function ordering ---------------------------------
-- Look for: WindowAgg over a Sort (before) vs WindowAgg over an Index
-- Scan that already returns rows in partition/order (after)
EXPLAIN (ANALYZE, BUFFERS)
SELECT customer_id, order_date,
       SUM(sales_amount) OVER (PARTITION BY customer_id ORDER BY order_date)
FROM sales;

-- ---- Scenario 10: materialized view vs live aggregation -------------------
EXPLAIN (ANALYZE, BUFFERS)
SELECT customer_id, SUM(sales_amount) FROM sales GROUP BY customer_id;

EXPLAIN (ANALYZE, BUFFERS)
SELECT customer_id, total_spent FROM customer_sales_summary;

-- ---- Scenario 11 (BONUS): when indexing an ORDER BY backfires -------------
-- Same query, before and after — deliberately no LIMIT. Compare "Buffers"
-- between the two runs: the indexed plan reads/hits millions more blocks
-- because it follows the index in order and fetches each matching heap
-- page individually (random I/O), instead of reading the table
-- sequentially and sorting in memory/temp files.
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM sales ORDER BY order_date DESC;
