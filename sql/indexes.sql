-- =====================================================================
-- indexes.sql
-- All indexes created for the optimization scenarios, grouped by the
-- scenario that introduces them. Each is also given a DROP statement so
-- the benchmark harness (scripts/run_benchmarks.py) can reset the schema
-- to a "no indexes" baseline before each run.
-- =====================================================================

-- Scenario 1: point lookup on Sales.CustomerID
CREATE INDEX IF NOT EXISTS idx_sales_customer
    ON sales (customer_id);

-- Scenario 2: range filter on Sales.OrderDate
CREATE INDEX IF NOT EXISTS idx_sales_orderdate
    ON sales (order_date);

-- Scenario 6 & 9: composite index for (customer_id, order_date) filters
-- and for the window function's PARTITION BY / ORDER BY clause.
CREATE INDEX IF NOT EXISTS idx_sales_customer_orderdate
    ON sales (customer_id, order_date);

-- Scenario 7: ORDER BY OrderDate DESC without a filter
CREATE INDEX IF NOT EXISTS idx_sales_orderdate_desc
    ON sales (order_date DESC);

-- Scenario 8: trailing-wildcard LIKE search on Customers.Name
CREATE INDEX IF NOT EXISTS idx_customers_name
    ON customers (name text_pattern_ops);

-- ---------------------------------------------------------------------
-- Teardown (used by the benchmark harness to re-establish a clean,
-- no-index baseline before timing the "slow" queries)
-- ---------------------------------------------------------------------
-- DROP INDEX IF EXISTS idx_sales_customer;
-- DROP INDEX IF EXISTS idx_sales_orderdate;
-- DROP INDEX IF EXISTS idx_sales_customer_orderdate;
-- DROP INDEX IF EXISTS idx_sales_orderdate_desc;
-- DROP INDEX IF EXISTS idx_customers_name;
