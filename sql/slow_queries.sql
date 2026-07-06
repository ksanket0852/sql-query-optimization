-- =====================================================================
-- slow_queries.sql
-- Baseline ("before") version of each optimization scenario, run
-- against the schema with NO indexes beyond the primary keys.
-- Pair each numbered query with the same number in optimized_queries.sql.
--
-- NOTE: several of these have no LIMIT and will print millions of rows if
-- you run the whole file with `psql -f`. For timing/plan output instead
-- of raw results, prefix a query with EXPLAIN ANALYZE (see
-- explain_plans.sql), or use scripts/run_benchmarks.py, which runs these
-- automatically and never prints result rows.
-- =====================================================================

-- Scenario 1: Missing index — point lookup on Sales.CustomerID
SELECT *
FROM sales
WHERE customer_id = 25000;

-- Scenario 2: Date filtering with a function wrapped around the column,
-- which prevents any index on order_date from being used.
SELECT *
FROM sales
WHERE EXTRACT(YEAR FROM order_date) = 2024;

-- Scenario 3: SELECT * pulls every column off the heap, including ones
-- the caller doesn't need.
SELECT *
FROM sales;

-- Scenario 4: JOIN that selects every column from all three tables.
SELECT *
FROM sales s
JOIN customers c ON s.customer_id = c.customer_id
JOIN products p ON s.product_id = p.product_id;

-- Scenario 5: GROUP BY aggregation with no supporting index.
SELECT customer_id, SUM(sales_amount) AS total_spent
FROM sales
GROUP BY customer_id;

-- Scenario 6: Multi-predicate filter with no composite index — the
-- planner can use at most a single-column index (or none) here.
SELECT *
FROM sales
WHERE customer_id = 100
  AND order_date > '2025-01-01';

-- Scenario 7: a pagination-style "most recent orders" query. With no
-- index, satisfying ORDER BY + LIMIT still requires scanning and
-- top-N-sorting the whole table before the first page can be returned.
SELECT *
FROM sales
ORDER BY order_date DESC
LIMIT 100;

-- Scenario 8: Leading-wildcard LIKE search — no index can satisfy this
-- because the match can start anywhere in the string.
SELECT *
FROM customers
WHERE name LIKE '%John%';

-- Scenario 9: Window function with no supporting index for the
-- PARTITION BY / ORDER BY, forcing a full sort of the whole table.
SELECT customer_id,
       order_date,
       SUM(sales_amount) OVER (
           PARTITION BY customer_id ORDER BY order_date
       ) AS running_total
FROM sales;

-- Scenario 10: Repeated, expensive aggregation that a reporting
-- dashboard might run on every page load.
SELECT customer_id, SUM(sales_amount) AS total_spent
FROM sales
GROUP BY customer_id;

-- Scenario 11 (BONUS — anti-pattern): the same ORDER BY as Scenario 7,
-- but with NO LIMIT. Included deliberately to show that indexing a sort
-- column does not always help — see optimized_queries.sql and the
-- report for why this one gets SLOWER after "optimization".
SELECT *
FROM sales
ORDER BY order_date DESC;
