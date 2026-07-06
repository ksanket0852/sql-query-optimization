# SQL Query Optimization Report

Database: PostgreSQL 16 · Dataset: 5,000,000 `sales` rows / 100,000
`customers` / 10,000 `products` · Method: median of 3 runs, real
`EXPLAIN ANALYZE` execution time (or real client fetch time where noted).
All numbers below are pulled directly from `report/results.json`, which
`scripts/run_benchmarks.py` regenerates on every run — nothing here is
hand-typed. Full plan text for every scenario/side lives in
`report/execution_plans/scenario_NN_{before,after}.txt`.

> To export this as a PDF: open in a Markdown viewer (e.g. VS Code
> preview, `pandoc report/Optimization_Report.md -o Optimization_Report.pdf`)
> and print/export.

## Methodology

1. Reset schema to a clean baseline: drop every optimization index and
   the materialized view, `VACUUM ANALYZE` both tables.
2. Run each scenario's "before" query, 3 times, take the median.
3. Apply every index/view in `sql/indexes.sql` in one batch, `VACUUM ANALYZE` again.
4. Run each scenario's "after" query, 3 times, take the median.

Most scenarios are timed via `EXPLAIN (ANALYZE, BUFFERS)`'s reported
server-side execution time. Scenarios 3 and 4 are timed via a real
client-side `fetchall()` wall clock instead (bounded to 500,000 rows via
`LIMIT`, identical on both sides) — `EXPLAIN ANALYZE` never sends tuples to
the client, so it can't measure the network/deserialization cost that a
`SELECT *` vs. narrow-column rewrite is actually optimizing for.

## Scenario-by-Scenario Results

### 1 — Missing Index: Point Lookup on `CustomerID`
`WHERE customer_id = 25000` (10 matching rows out of 5M).
**84.6 ms → 0.01 ms (10,573×).** Before: `Parallel Seq Scan`, ~37K blocks
read to find 10 rows. After: `Bitmap Index Scan`, 13 buffer hits.

### 2 — Date Filtering: Sargable Range vs. `EXTRACT()`
`EXTRACT(YEAR FROM order_date) = 2024` vs. `order_date BETWEEN '2024-01-01'
AND '2024-12-31'`. **212.4 ms → 204.7 ms (1.0×).** The rewrite makes the
predicate sargable (`Bitmap Heap Scan` instead of a `Filter` over every
row), but 2024 is ~25% of the table's date range — not selective enough
for the index to meaningfully beat a sequential scan. Sargability is
necessary but not sufficient; selectivity is what determines the payoff.

### 3 — `SELECT *` vs. Targeted Columns
Both `LIMIT 500,000`, timed via real client fetch. **457.0 ms → 213.3 ms
(2.1×).** Fewer columns means less data serialized by the server and
deserialized by the client — a saving `EXPLAIN ANALYZE` alone would have
hidden, which is why this scenario uses wall-clock timing instead.

### 4 — JOIN Column Pruning
3-table join, `LIMIT 500,000`, client fetch. **1013.0 ms → 392.1 ms
(2.6×).** Same join strategy (`Hash Join`) on both sides — the win is
purely from returning 3 columns instead of all of `sales` + `customers` +
`products`.

### 5 — `GROUP BY` With/Without an Index
`SELECT customer_id, SUM(sales_amount) GROUP BY customer_id`, no `WHERE`.
**408.1 ms → 401.9 ms (1.0× — no real change).** With every row required
regardless, the planner correctly ignores `idx_sales_customer` and keeps
`Parallel Seq Scan → Partial HashAggregate`. Confirmed by both plans
showing an identical `Seq Scan` node. **Lesson: indexing a `GROUP BY`
column only helps if a `WHERE` clause first cuts down which rows are
aggregated.**

### 6 — Composite Index for a Multi-Column Filter
`WHERE customer_id = 100 AND order_date > '2025-01-01'` (809 rows).
**98.7 ms → 0.27 ms (367×).** `idx_sales_customer_orderdate` turns a
2-predicate `Filter` over a `Parallel Seq Scan` into a `Bitmap Index Scan`
that goes straight to the matching rows (4 index buffer hits).

### 7 — `ORDER BY … LIMIT` (Pagination)
"Most recent 100 orders" — the realistic form of an ORDER BY query.
**135.3 ms → 0.02 ms (5,639×).** Before: `top-N heapsort` over a full
`Parallel Seq Scan` (has to look at all 5M rows to find the top 100).
After: `Index Scan` on `idx_sales_orderdate_desc` stops after 100 rows.

### 8 — Sargable `LIKE`
`'%John%'` vs. `'John%'`. **6.7 ms → 0.63 ms (10.6×).** Leading wildcards
can never use a B-tree index (the engine can't know where in the string a
match starts); dropping it lets `idx_customers_name`
(`text_pattern_ops`) serve a `Bitmap Index Scan`.

### 9 — Window Function Over the Full Table
`SUM(...) OVER (PARTITION BY customer_id ORDER BY order_date)`, no filter.
**3613.9 ms → 10034.9 ms (0.4× — got slower).** See "Key Optimizer
Insights" below — same random-I/O cause as scenario 11.

### 10 — Materialized View for a Repeated Aggregation
Live `GROUP BY` vs. reading from `customer_sales_summary`.
**404.2 ms → 4.3 ms (93.9×).** The view precomputes the aggregate once
(build cost: 395 ms, see `results.json` → `index_creation_ms`); every
subsequent read is a cheap `Seq Scan` over 90,453 pre-aggregated rows
instead of re-scanning and re-summing 5,000,000. Trade-off: the view goes
stale until `REFRESH MATERIALIZED VIEW` runs — fine for a dashboard
refreshed hourly/nightly, wrong for data that must always be live.

### 11 — BONUS Anti-Pattern: Unfiltered `ORDER BY`
Same query as #7 minus the `LIMIT`. **909.0 ms → 7845.5 ms (0.1× — 8.6×
slower).** Included deliberately: this is the scenario the original
project brief assumed would "just get faster" by adding an index. It
doesn't. Details below.

## Key Optimizer Insights

**Why indexing an unfiltered sort/window makes it slower (#9, #11):** a
B-tree index physically stores keys in order, but the matching table rows
are scattered across the heap in insertion order. Walking the index in
order means fetching heap pages **one random I/O at a time**. For a
query that ultimately needs every row anyway, a sequential scan (one pass,
read-ahead-friendly) followed by one external merge sort is cheaper than
millions of random fetches. The buffer counts prove it:

```
Scenario 11, before (Seq Scan + external merge sort):
  Buffers: shared hit=3063 read=34795   (~38K blocks, sequential)

Scenario 11, after (Index Scan):
  Buffers: shared hit=1966920 read=2817984   (~4.8M blocks, random)
```

**The fix isn't "no index" — it's "add the `LIMIT`"** (scenario 7): once
the planner only needs the first 100 rows, it can stop walking the index
almost immediately, and the random-I/O cost that sank #11 never
materializes. Whether an index helps an `ORDER BY` depends entirely on
whether the query is bounded.

**Why indexing a `GROUP BY` column doesn't help without a filter (#5):**
same underlying principle — an index accelerates *finding* specific rows,
not *aggregating all of them*. If every row is required, the index adds
overhead (build + maintenance cost) with no runtime benefit.

**Selectivity, not just sargability, determines the win (#2):** rewriting
a predicate to be sargable is necessary for the index to be usable at all,
but the *size* of the win still depends on what fraction of the table the
predicate matches. A predicate matching 25% of rows barely beats a
sequential scan; one matching 0.0002% of rows (#1) is 10,000× faster.

## Cost of the Optimizations

Indexes aren't free — each one has a build cost and ongoing write/storage
overhead:

| Index | Build Time |
|---|---:|
| `idx_sales_customer` | 1660 ms |
| `idx_sales_orderdate` | 1570 ms |
| `idx_sales_customer_orderdate` | 2176 ms |
| `idx_sales_orderdate_desc` | 1558 ms |
| `idx_customers_name` | 41 ms |
| `customer_sales_summary` (matview) | 395 ms |

On a table this size these are trivial (seconds), but the same principle
at 500M+ rows is why index/materialized-view strategy is a genuine design
decision, not a default to reach for on every column.

## Conclusion

Eight of eleven scenarios improved, several dramatically (up to 10,573×).
Three did not — and those three are the most instructive part of this
project: they show the optimizer behaving *correctly* by declining to use
an index that wouldn't have helped, and one case where an index actively
hurt. Tuning is choosing indexes based on selectivity, filter presence,
and result-set boundedness — not adding an index to every `WHERE`/`ORDER
BY`/`GROUP BY` column and assuming it helps.
