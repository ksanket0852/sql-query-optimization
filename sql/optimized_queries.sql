-- =====================================================================
-- optimized_queries.sql
-- "After" version of each scenario in slow_queries.sql, run once the
-- relevant index(es) from indexes.sql have been created.
--
-- NOTE: several of these have no LIMIT and will print millions of rows if
-- you run the whole file with `psql -f`. For timing/plan output instead
-- of raw results, prefix a query with EXPLAIN ANALYZE (see
-- explain_plans.sql), or use scripts/run_benchmarks.py, which runs these
-- automatically and never prints result rows.
-- =====================================================================

-- Scenario 1: same query, now served by idx_sales_customer.
SELECT *
FROM sales
WHERE customer_id = 25000;

-- Scenario 2: rewritten as a sargable range predicate so
-- idx_sales_orderdate can be used instead of a full scan.
SELECT *
FROM sales
WHERE order_date BETWEEN '2024-01-01' AND '2024-12-31';

-- Scenario 3: only the columns the caller actually needs.
SELECT customer_id, sales_amount
FROM sales;

-- Scenario 4: only the columns needed for the report, reducing the
-- amount of data materialized and sent back to the client.
SELECT c.name, p.product_name, s.sales_amount
FROM sales s
JOIN customers c ON s.customer_id = c.customer_id
JOIN products p ON s.product_id = p.product_id;

-- Scenario 5: identical query text — the improvement comes entirely
-- from idx_sales_customer letting the planner avoid a full scan/sort
-- before the GROUP BY (see explain_plans.sql for the plan difference).
SELECT customer_id, SUM(sales_amount) AS total_spent
FROM sales
GROUP BY customer_id;

-- Scenario 6: same predicate, now served by the composite index
-- idx_sales_customer_orderdate in a single index range scan.
SELECT *
FROM sales
WHERE customer_id = 100
  AND order_date > '2025-01-01';

-- Scenario 7: same query, now served by idx_sales_orderdate_desc. The
-- planner walks the index and stops after 100 rows — no need to sort
-- (or even touch) the other ~4,999,900 rows in the table.
SELECT *
FROM sales
ORDER BY order_date DESC
LIMIT 100;

-- Scenario 8: dropped the leading wildcard so the search is sargable
-- against idx_customers_name (text_pattern_ops).
SELECT *
FROM customers
WHERE name LIKE 'John%';

-- Scenario 9: same query, now served by idx_sales_customer_orderdate,
-- which already provides the PARTITION BY / ORDER BY ordering.
SELECT customer_id,
       order_date,
       SUM(sales_amount) OVER (
           PARTITION BY customer_id ORDER BY order_date
       ) AS running_total
FROM sales;

-- Scenario 10: precompute the aggregation once and let reporting
-- queries read from the materialized view instead of re-scanning Sales.
CREATE MATERIALIZED VIEW IF NOT EXISTS customer_sales_summary AS
SELECT customer_id, SUM(sales_amount) AS total_spent
FROM sales
GROUP BY customer_id;

-- Refresh on a schedule (e.g. nightly, or after each ETL batch load) —
-- not on every read, which is the whole point of the materialized view.
-- REFRESH MATERIALIZED VIEW customer_sales_summary;

SELECT customer_id, total_spent
FROM customer_sales_summary;

-- Scenario 11 (BONUS — anti-pattern): SAME query as the "before" side.
-- idx_sales_orderdate_desc technically satisfies the ORDER BY without a
-- Sort node, but walking the index visits ~5,000,000 heap pages in
-- random order instead of a cheap sequential scan + one external merge
-- sort. Measured on this dataset, this makes the query SLOWER after
-- "optimization" — see report/execution_plans/scenario_11_*.txt and the
-- report's "Key Optimizer Insights" section for the buffer I/O evidence.
SELECT *
FROM sales
ORDER BY order_date DESC;
