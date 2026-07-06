"""
Runs every scenario in scenarios.py twice: once against a clean,
no-optimization-index baseline ("before"), and once after applying each
scenario's index/view ("after"). Records real EXPLAIN ANALYZE execution
times (or real client fetch times, see scenarios.py) plus full plan text,
and writes:

  report/results.json         - machine-readable summary
  report/results_table.md     - markdown before/after table
  report/execution_plans/*.txt - one file per scenario/side with the plan

Usage:
    python run_benchmarks.py [--dsn "dbname=sql_optimization_demo"] [--runs 3]
"""

import argparse
import json
import os
import statistics
import time

import psycopg2

from scenarios import SCENARIOS, ALL_OPTIMIZATION_INDEXES

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPORT_DIR = os.path.join(SCRIPT_DIR, "..", "report")
PLANS_DIR = os.path.join(REPORT_DIR, "execution_plans")


def explain_time(cur, sql, runs):
    times = []
    plan_text = ""
    for i in range(runs):
        cur.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT TEXT) " + sql)
        text = "\n".join(row[0] for row in cur.fetchall())
        plan_text = text
        for line in text.splitlines():
            if line.strip().startswith("Execution Time"):
                ms = float(line.strip().split(":")[1].replace("ms", "").strip())
                times.append(ms)
    return statistics.median(times), plan_text


def fetch_time(cur, sql, runs):
    times = []
    row_count = 0
    for _ in range(runs):
        t0 = time.perf_counter()
        cur.execute(sql)
        rows = cur.fetchall()
        t1 = time.perf_counter()
        row_count = len(rows)
        times.append((t1 - t0) * 1000)
    plan_text = f"(client-side fetchall wall-clock timing — {row_count:,} rows returned per run)"
    return statistics.median(times), plan_text


def measure(cur, sql, metric, runs):
    if metric == "explain":
        return explain_time(cur, sql, runs)
    return fetch_time(cur, sql, runs)


def reset_baseline(cur):
    for idx in ALL_OPTIMIZATION_INDEXES:
        cur.execute(f"DROP INDEX IF EXISTS {idx};")
    cur.execute("DROP MATERIALIZED VIEW IF EXISTS customer_sales_summary;")
    cur.execute("VACUUM ANALYZE sales;")
    cur.execute("VACUUM ANALYZE customers;")


def apply_all_optimizations(cur, scenarios):
    seen = set()
    timings = {}
    for scenario in scenarios:
        for stmt in scenario["index_setup"]:
            if stmt in seen:
                continue
            seen.add(stmt)
            t0 = time.perf_counter()
            cur.execute(stmt)
            timings[stmt] = (time.perf_counter() - t0) * 1000
    cur.execute("VACUUM ANALYZE sales;")
    cur.execute("VACUUM ANALYZE customers;")
    return timings


def write_plan(scenario_id, label, text):
    os.makedirs(PLANS_DIR, exist_ok=True)
    path = os.path.join(PLANS_DIR, f"scenario_{scenario_id:02d}_{label}.txt")
    with open(path, "w") as f:
        f.write(text + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dsn", default="dbname=sql_optimization_demo")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()

    conn = psycopg2.connect(args.dsn)
    conn.autocommit = True
    cur = conn.cursor()

    print("Resetting to a clean, no-optimization-index baseline...")
    reset_baseline(cur)

    results = []
    print("Running BEFORE measurements...")
    for scenario in SCENARIOS:
        ms, plan = measure(cur, scenario["before"], scenario["metric"], args.runs)
        write_plan(scenario["id"], "before", plan)
        results.append({"id": scenario["id"], "title": scenario["title"], "before_ms": ms})
        print(f"  [{scenario['id']:2d}] {scenario['title']}: {ms:.2f} ms")

    print("\nApplying optimizations (indexes / materialized view)...")
    index_timings = apply_all_optimizations(cur, SCENARIOS)
    for stmt, ms in index_timings.items():
        print(f"  {ms:8.2f} ms  {stmt}")

    print("\nRunning AFTER measurements...")
    for scenario, result in zip(SCENARIOS, results):
        ms, plan = measure(cur, scenario["after"], scenario["metric"], args.runs)
        write_plan(scenario["id"], "after", plan)
        result["after_ms"] = ms
        result["speedup_x"] = round(result["before_ms"] / ms, 1) if ms > 0 else None
        print(f"  [{scenario['id']:2d}] {scenario['title']}: {ms:.2f} ms "
              f"({result['speedup_x']}x faster)")

    cur.close()
    conn.close()

    os.makedirs(REPORT_DIR, exist_ok=True)
    with open(os.path.join(REPORT_DIR, "results.json"), "w") as f:
        json.dump({"runs_per_measurement": args.runs, "scenarios": results,
                    "index_creation_ms": index_timings}, f, indent=2)

    write_markdown_table(results)
    print("\nResults written to report/results.json and report/results_table.md")


def write_markdown_table(results):
    lines = [
        "| # | Scenario | Before (ms) | After (ms) | Speedup |",
        "|---|----------|------------:|-----------:|--------:|",
    ]
    for r in results:
        speedup = f"{r['speedup_x']}x" if r["speedup_x"] else "n/a"
        lines.append(
            f"| {r['id']} | {r['title']} | {r['before_ms']:.2f} | "
            f"{r['after_ms']:.2f} | {speedup} |"
        )
    with open(os.path.join(REPORT_DIR, "results_table.md"), "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
