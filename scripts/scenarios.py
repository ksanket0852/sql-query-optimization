"""
Defines the 10 optimization scenarios benchmarked by run_benchmarks.py.

Each scenario has:
  id           - scenario number, matches slow_queries.sql / optimized_queries.sql
  title        - short human-readable name
  before / after - SQL text to time
  metric       - "explain" (server-side EXPLAIN ANALYZE execution time) or
                  "fetch" (real client-side wall-clock fetch time, used when
                  the optimization's benefit is reduced data transfer rather
                  than a cheaper server-side plan)
  index_setup  - DDL to run once, after all "before" measurements are taken,
                  to bring the schema into its "after" state
"""

SCENARIOS = [
    {
        "id": 1,
        "title": "Missing Index — Point Lookup on CustomerID",
        "before": "SELECT * FROM sales WHERE customer_id = 25000;",
        "after": "SELECT * FROM sales WHERE customer_id = 25000;",
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales (customer_id);"
        ],
    },
    {
        "id": 2,
        "title": "Date Filtering — Sargable Range vs Function on Column",
        "before": "SELECT * FROM sales WHERE EXTRACT(YEAR FROM order_date) = 2024;",
        "after": "SELECT * FROM sales WHERE order_date BETWEEN '2024-01-01' AND '2024-12-31';",
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_sales_orderdate ON sales (order_date);"
        ],
    },
    {
        "id": 3,
        "title": "SELECT * vs Targeted Columns",
        "before": "SELECT * FROM sales LIMIT 500000;",
        "after": "SELECT customer_id, sales_amount FROM sales LIMIT 500000;",
        "metric": "fetch",
        "index_setup": [],
    },
    {
        "id": 4,
        "title": "JOIN Column Pruning",
        "before": (
            "SELECT * FROM sales s "
            "JOIN customers c ON s.customer_id = c.customer_id "
            "JOIN products p ON s.product_id = p.product_id LIMIT 500000;"
        ),
        "after": (
            "SELECT c.name, p.product_name, s.sales_amount FROM sales s "
            "JOIN customers c ON s.customer_id = c.customer_id "
            "JOIN products p ON s.product_id = p.product_id LIMIT 500000;"
        ),
        "metric": "fetch",
        "index_setup": [],
    },
    {
        "id": 5,
        "title": "GROUP BY Aggregation With/Without an Index",
        "before": "SELECT customer_id, SUM(sales_amount) FROM sales GROUP BY customer_id;",
        "after": "SELECT customer_id, SUM(sales_amount) FROM sales GROUP BY customer_id;",
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_sales_customer ON sales (customer_id);"
        ],
    },
    {
        "id": 6,
        "title": "Composite Index for a Multi-Column Filter",
        "before": "SELECT * FROM sales WHERE customer_id = 100 AND order_date > '2025-01-01';",
        "after": "SELECT * FROM sales WHERE customer_id = 100 AND order_date > '2025-01-01';",
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_sales_customer_orderdate "
            "ON sales (customer_id, order_date);"
        ],
    },
    {
        "id": 7,
        "title": "ORDER BY + LIMIT Satisfied by an Index (Pagination)",
        "before": "SELECT * FROM sales ORDER BY order_date DESC LIMIT 100;",
        "after": "SELECT * FROM sales ORDER BY order_date DESC LIMIT 100;",
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_sales_orderdate_desc ON sales (order_date DESC);"
        ],
    },
    {
        "id": 8,
        "title": "LIKE Pattern Sargability",
        "before": "SELECT * FROM customers WHERE name LIKE '%John%';",
        "after": "SELECT * FROM customers WHERE name LIKE 'John%';",
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_customers_name ON customers (name text_pattern_ops);"
        ],
    },
    {
        "id": 9,
        "title": "Window Function Ordering",
        "before": (
            "SELECT customer_id, order_date, "
            "SUM(sales_amount) OVER (PARTITION BY customer_id ORDER BY order_date) "
            "FROM sales;"
        ),
        "after": (
            "SELECT customer_id, order_date, "
            "SUM(sales_amount) OVER (PARTITION BY customer_id ORDER BY order_date) "
            "FROM sales;"
        ),
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_sales_customer_orderdate "
            "ON sales (customer_id, order_date);"
        ],
    },
    {
        "id": 10,
        "title": "Materialized View for Repeated Aggregation",
        "before": "SELECT customer_id, SUM(sales_amount) FROM sales GROUP BY customer_id;",
        "after": "SELECT customer_id, total_spent FROM customer_sales_summary;",
        "metric": "explain",
        "index_setup": [
            "CREATE MATERIALIZED VIEW IF NOT EXISTS customer_sales_summary AS "
            "SELECT customer_id, SUM(sales_amount) AS total_spent FROM sales "
            "GROUP BY customer_id;"
        ],
    },
    {
        "id": 11,
        "title": "BONUS: When an Index Hurts — Unfiltered Full-Table ORDER BY",
        "before": "SELECT * FROM sales ORDER BY order_date DESC;",
        "after": "SELECT * FROM sales ORDER BY order_date DESC;",
        "metric": "explain",
        "index_setup": [
            "CREATE INDEX IF NOT EXISTS idx_sales_orderdate_desc ON sales (order_date DESC);"
        ],
    },
]

ALL_OPTIMIZATION_INDEXES = [
    "idx_sales_customer",
    "idx_sales_orderdate",
    "idx_sales_customer_orderdate",
    "idx_sales_orderdate_desc",
    "idx_customers_name",
]
