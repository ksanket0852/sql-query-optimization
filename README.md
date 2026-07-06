# SQL Query Optimization — PostgreSQL Performance Tuning

A hands-on demonstration of SQL performance tuning on a 5-million-row fact
table: indexing, sargable query rewriting, execution-plan analysis, and
materialized views — with every number in this document **measured**, not
estimated. See [`report/Optimization_Report.md`](report/Optimization_Report.md)
for the full scenario-by-scenario write-up and
[`report/execution_plans/`](report/execution_plans/) for the raw
`EXPLAIN ANALYZE` output behind each result.

## 1. Project Overview

Most "SQL project" portfolios stop at writing correct queries. This one
measures what actually happens on the database engine: real execution
times before and after each optimization, real query plans, and — just as
important — two scenarios where the "obvious" optimization made things
**worse**, with an explanation of why (see §9). The goal is to demonstrate
the *tuning mindset* (selectivity, sargability, I/O patterns, planner
behavior), not just SQL syntax.

## 2. Dataset Description

Synthetic but realistic retail data, generated with Python (Faker +
NumPy/Pandas) via [`scripts/generate_data.py`](scripts/generate_data.py):

| Table       | Rows      | Notes                                             |
|-------------|-----------|----------------------------------------------------|
| `customers` | 100,000   | Faker names/cities, 16 US states                   |
| `products`  | 10,000    | 10 categories, prices $5–$2,000                    |
| `sales`     | 5,000,000 | Zipf-skewed `customer_id` (a few "power" customers), dates 2022–2025 |

Data is regenerated locally (not committed — see §4) so the project stays
reproducible without shipping a 170 MB CSV in git history.

## 3. Database Schema

```
customers (customer_id PK, name, city, state, join_date)
products  (product_id PK, product_name, category, price)
sales     (sale_id PK, customer_id, product_id, order_date, quantity, sales_amount)
```

Full DDL: [`sql/create_tables.sql`](sql/create_tables.sql). `sales` has no
foreign keys by design — bulk-loading millions of rows via `COPY` with
per-row FK checks would defeat the point of a fast load; integrity is an
ETL-layer concern here, mirroring how large fact tables are typically
loaded in enterprise warehouses (see §10).

## 4. Environment Setup

```bash
# 1. PostgreSQL (tested on 16)
brew install postgresql@16 && brew services start postgresql@16
createdb sql_optimization_demo

# 2. Python environment
cd SQL-Query-Optimization
python3 -m venv venv && source venv/bin/activate
pip install faker pandas numpy psycopg2-binary

# 3. Generate data (~20s for the default 5M sales rows)
python scripts/generate_data.py

# 4. Create schema and load
psql -d sql_optimization_demo -f sql/create_tables.sql
psql -d sql_optimization_demo \
     -v customers_csv="$(pwd)/dataset/customers.csv" \
     -v products_csv="$(pwd)/dataset/products.csv" \
     -v sales_csv="$(pwd)/dataset/sales.csv" \
     -f sql/load_data.sql

# 5. Run the full before/after benchmark
python scripts/run_benchmarks.py
```

`run_benchmarks.py` resets the schema to a clean, no-optimization-index
baseline, times every scenario, applies all indexes/views from
[`sql/indexes.sql`](sql/indexes.sql), times every scenario again, and
writes `report/results.json`, `report/results_table.md`, and one plan file
per scenario/side under `report/execution_plans/`.

## 5. Baseline Query Performance

Selected baseline (no-index) timings on this 5M-row dataset, measured as
the median `EXPLAIN ANALYZE` execution time over 3 runs:

| Query                                    | Baseline Time |
|-------------------------------------------|--------------:|
| Point lookup, `WHERE customer_id = 25000` |      84.6 ms |
| Full-table `GROUP BY customer_id`         |     408.1 ms |
| Unfiltered window function over 5M rows   |    3613.9 ms |
| Unfiltered `ORDER BY order_date DESC`     |     909.0 ms |

None of these are large by "big data" standards — they're deliberately
sized so the *relative* improvement (or regression) is the point, on
hardware anyone can reproduce.

## 6. Optimization Techniques Applied

| # | Technique                          | File(s)                                             |
|---|-------------------------------------|------------------------------------------------------|
| 1 | Single-column B-tree index          | `sql/indexes.sql` → `idx_sales_customer`             |
| 2 | Sargable date range vs. `EXTRACT()` | `sql/optimized_queries.sql` scenario 2                |
| 3 | Column pruning (avoid `SELECT *`)   | scenario 3                                            |
| 4 | JOIN column pruning                 | scenario 4                                            |
| 5 | Index on a GROUP BY column          | scenario 5 (see §9 — doesn't help here)               |
| 6 | Composite (multi-column) index      | `idx_sales_customer_orderdate`                        |
| 7 | Index for `ORDER BY … LIMIT`        | `idx_sales_orderdate_desc`                            |
| 8 | Sargable `LIKE` (trailing wildcard) | `idx_customers_name` (`text_pattern_ops`)             |
| 9 | Composite index for a window function | reuses `idx_sales_customer_orderdate` (see §9)      |
| 10| Materialized view for hot aggregations | `customer_sales_summary`                          |
| 11| **Anti-pattern** — index on unfiltered `ORDER BY` | see §9                                  |

Full query pairs: [`sql/slow_queries.sql`](sql/slow_queries.sql) /
[`sql/optimized_queries.sql`](sql/optimized_queries.sql). All indexes:
[`sql/indexes.sql`](sql/indexes.sql).

## 7. Execution Plan Evidence

Rather than screenshots, every plan is captured as text via
`EXPLAIN (ANALYZE, BUFFERS)` — see
[`sql/explain_plans.sql`](sql/explain_plans.sql) to reproduce manually in
psql/pgAdmin/DBeaver, or the already-captured output in
`report/execution_plans/scenario_NN_{before,after}.txt`. Two excerpts worth
looking at directly:

- `scenario_01_after.txt` — `Bitmap Index Scan` (the planner picked the
  composite `idx_sales_customer_orderdate`, since a single-column index
  on `customer_id` also existed by then — either satisfies this query),
  10 rows read via 13 buffer hits, vs. `scenario_01_before.txt`'s
  `Parallel Seq Scan` touching ~37K blocks to find the same 10 rows.
- `scenario_11_after.txt` — `Index Scan using idx_sales_orderdate_desc`
  with **`Buffers: shared hit=2137835 read=2849718`** (≈5M random block
  accesses) vs. `scenario_11_before.txt`'s `Seq Scan` + `external merge`
  sort touching ~38K blocks *sequentially*. This is the buffer evidence
  behind the regression in §9.

## 8. Before vs. After Performance

All numbers below are the median of 3 runs, taken directly from
[`report/results_table.md`](report/results_table.md) (regenerated each
time `run_benchmarks.py` runs — nothing here is hand-typed):

| # | Scenario | Before | After | Speedup |
|---|----------|-------:|------:|--------:|
| 1 | Point lookup on `CustomerID` | 84.6 ms | 0.01 ms | **10,573×** |
| 2 | Date filter (sargable vs. `EXTRACT`) | 212.4 ms | 204.7 ms | 1.0× |
| 3 | `SELECT *` vs. targeted columns | 457.0 ms | 213.3 ms | 2.1× |
| 4 | JOIN column pruning | 1013.0 ms | 392.1 ms | 2.6× |
| 5 | `GROUP BY` with/without index | 408.1 ms | 401.9 ms | 1.0× |
| 6 | Composite index, multi-column filter | 98.7 ms | 0.27 ms | **367×** |
| 7 | `ORDER BY … LIMIT` (pagination) | 135.3 ms | 0.02 ms | **5,639×** |
| 8 | Sargable `LIKE` | 6.7 ms | 0.63 ms | 10.6× |
| 9 | Window function over full table | 3613.9 ms | 10034.9 ms | **0.4× (slower)** |
| 10| Materialized view | 404.2 ms | 4.3 ms | 93.9× |
| 11| BONUS anti-pattern: unfiltered `ORDER BY` | 909.0 ms | 7845.5 ms | **0.1× (slower)** |

## 9. Key Optimizer Insights

Scenarios 5, 9, and 11 are the most valuable results in this project
precisely *because* the index didn't help:

- **#5 — indexing a `GROUP BY` column doesn't speed up a full-table
  aggregate.** With no `WHERE` clause, every row must be read and summed
  regardless of any index; the planner correctly keeps using
  `Seq Scan → HashAggregate` and ignores `idx_sales_customer` entirely.
- **#9 and #11 — indexing an unfiltered sort/window makes it *slower*.**
  A B-tree index returns rows in order, but fetching the matching heap
  page for each index entry is one random I/O per row. For a query that
  ultimately touches the whole table, a sequential scan + one external
  merge sort (sequential I/O throughout) beats ~5,000,000 random page
  fetches — confirmed by the buffer counts in §7 (~38K sequential blocks
  vs. ~5M random ones).
- **The fix for #11 is #7**: add a `LIMIT`. An index absolutely wins for
  "give me the 100 most recent orders" (0.02 ms) because the planner can
  stop after the first 100 index entries — it's the *unbounded* full-table
  sort where indexing backfires.
- **#2's modest 1.0× gain** shows selectivity matters: the 2024 date range
  covers ~25% of all rows, so a `Bitmap Heap Scan` barely beats a
  `Parallel Seq Scan` — indexing only pays off when the predicate is
  selective enough to avoid touching most of the table anyway.

The practical takeaway: **an index is a bet that the planner will only pay
off if the query is selective or bounded.** Blindly indexing every
filter/sort/group column is not free — each index in §6 also cost
1.5–2.2 seconds to build and adds ongoing write overhead (see
`report/results.json` → `index_creation_ms`).

## 10. How This Maps to Teradata

| PostgreSQL          | Teradata Equivalent                |
|----------------------|-------------------------------------|
| B-tree Index         | Secondary Index (NUSI/USI)          |
| Primary Key          | Unique Primary Index (UPI)          |
| `EXPLAIN ANALYZE`     | `EXPLAIN`                            |
| `VACUUM ANALYZE`      | `COLLECT STATISTICS`                 |
| Materialized View     | Join Index / Aggregate Join Index    |
| Seq Scan              | Full Table Scan (FTS)                |
| Index Scan            | RowHash / Index Access               |
| Sargable rewrite      | Query rewrite (same principle)       |
| (not modeled here)    | Partitioned Primary Index (PPI)      |

The engines differ, but the tuning questions are identical: is this
predicate sargable, is the index selective enough to be worth the I/O,
and does the optimizer's chosen plan match what the data actually looks
like.

## Repository Structure

```
SQL-Query-Optimization/
├── dataset/          generated CSVs (gitignored — see §4)
├── sql/              schema, load script, query pairs, indexes, explain plans
├── scripts/          data generator + benchmark harness
├── screenshots/      optional visual plan captures (pgAdmin/DBeaver)
├── report/           results.json, results_table.md, execution_plans/, full report
└── README.md
```

## Future Improvements

- Partition `sales` by `order_date` (Postgres declarative partitioning /
  Teradata PPI) and re-measure scenarios 2, 7, and 11.
- Compare `HASH` vs. `MERGE` join strategies via planner hints
  (`SET enable_hashjoin = off`) for scenario 4.
- Incremental materialized view refresh instead of full `REFRESH`.
- Re-run the benchmark at 10M+ rows to see whether scenario 9/11's
  regression grows worse (it should — random I/O cost scales with table
  size, sequential I/O scales sub-linearly due to read-ahead).
# enterprise-sales-dwh
# sql-query-optimization
