| # | Scenario | Before (ms) | After (ms) | Speedup |
|---|----------|------------:|-----------:|--------:|
| 1 | Missing Index — Point Lookup on CustomerID | 120.37 | 0.08 | 1563.2x |
| 2 | Date Filtering — Sargable Range vs Function on Column | 433.75 | 365.11 | 1.2x |
| 3 | SELECT * vs Targeted Columns | 1084.07 | 466.09 | 2.3x |
| 4 | JOIN Column Pruning | 2234.13 | 857.74 | 2.6x |
| 5 | GROUP BY Aggregation With/Without an Index | 786.62 | 950.26 | 0.8x |
| 6 | Composite Index for a Multi-Column Filter | 123.73 | 0.78 | 159.2x |
| 7 | ORDER BY + LIMIT Satisfied by an Index (Pagination) | 302.97 | 0.13 | 2278.0x |
| 8 | LIKE Pattern Sargability | 9.22 | 0.89 | 10.4x |
| 9 | Window Function Ordering | 5456.92 | 14749.09 | 0.4x |
| 10 | Materialized View for Repeated Aggregation | 762.80 | 6.64 | 114.8x |
| 11 | BONUS: When an Index Hurts — Unfiltered Full-Table ORDER BY | 1702.07 | 10559.97 | 0.2x |
