"""
Generates customers.csv, products.csv, and sales.csv for the
SQL Query Optimization project.

Customers and products use Faker for realistic text fields (small row
counts, so per-row generation is fine). Sales is generated with vectorized
NumPy/Pandas since it needs to scale to millions of rows quickly.

Usage:
    python generate_data.py [--customers 100000] [--products 10000] [--sales 5000000]
"""

import argparse
import os

import numpy as np
import pandas as pd
from faker import Faker

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATASET_DIR = os.path.join(SCRIPT_DIR, "..", "dataset")

CATEGORIES = [
    "Electronics", "Home & Kitchen", "Apparel", "Sports & Outdoors",
    "Toys & Games", "Books", "Beauty", "Grocery", "Automotive", "Office Supplies",
]

US_STATES = [
    "California", "Texas", "New York", "Florida", "Illinois", "Pennsylvania",
    "Ohio", "Georgia", "North Carolina", "Michigan", "New Jersey", "Virginia",
    "Washington", "Arizona", "Massachusetts", "Colorado",
]


def generate_customers(n, seed):
    fake = Faker()
    Faker.seed(seed)
    rows = []
    start = pd.Timestamp("2018-01-01")
    end = pd.Timestamp("2025-12-31")
    join_dates = start + pd.to_timedelta(
        np.random.default_rng(seed).integers(0, (end - start).days, size=n), unit="D"
    )
    for i in range(n):
        rows.append((i + 1, fake.name(), fake.city(), np.random.choice(US_STATES)))
    df = pd.DataFrame(rows, columns=["customer_id", "name", "city", "state"])
    df["join_date"] = join_dates.date
    return df


def generate_products(n, seed):
    fake = Faker()
    Faker.seed(seed + 1)
    rng = np.random.default_rng(seed + 1)
    names = [f"{fake.word().capitalize()} {fake.word().capitalize()}" for _ in range(n)]
    categories = rng.choice(CATEGORIES, size=n)
    prices = rng.uniform(5, 2000, size=n).round(2)
    df = pd.DataFrame({
        "product_id": np.arange(1, n + 1),
        "product_name": names,
        "category": categories,
        "price": prices,
    })
    return df


def generate_sales(n, num_customers, num_products, product_prices, seed):
    rng = np.random.default_rng(seed + 2)

    # Skew customer_id selection so some customers are much more active
    # than others (mirrors real retail data and makes index scans meaningful).
    customer_ids = rng.zipf(a=1.3, size=n)
    customer_ids = 1 + (customer_ids % num_customers)

    product_ids = rng.integers(1, num_products + 1, size=n)
    quantities = rng.integers(1, 11, size=n)

    start = pd.Timestamp("2022-01-01")
    end = pd.Timestamp("2025-12-31")
    order_dates = start + pd.to_timedelta(
        rng.integers(0, (end - start).days, size=n), unit="D"
    )

    unit_prices = product_prices[product_ids - 1]
    noise = rng.uniform(0.95, 1.05, size=n)
    sales_amount = (unit_prices * quantities * noise).round(2)

    df = pd.DataFrame({
        "sale_id": np.arange(1, n + 1),
        "customer_id": customer_ids,
        "product_id": product_ids,
        "order_date": order_dates.date,
        "quantity": quantities,
        "sales_amount": sales_amount,
    })
    return df


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--customers", type=int, default=100_000)
    parser.add_argument("--products", type=int, default=10_000)
    parser.add_argument("--sales", type=int, default=5_000_000)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    os.makedirs(DATASET_DIR, exist_ok=True)

    print(f"Generating {args.customers:,} customers...")
    customers = generate_customers(args.customers, args.seed)
    customers.to_csv(os.path.join(DATASET_DIR, "customers.csv"), index=False)

    print(f"Generating {args.products:,} products...")
    products = generate_products(args.products, args.seed)
    products.to_csv(os.path.join(DATASET_DIR, "products.csv"), index=False)

    print(f"Generating {args.sales:,} sales rows...")
    sales = generate_sales(
        args.sales, args.customers, args.products,
        products["price"].to_numpy(), args.seed,
    )
    sales.to_csv(os.path.join(DATASET_DIR, "sales.csv"), index=False)

    print("Done. Files written to", os.path.abspath(DATASET_DIR))
    for name, df in [("customers", customers), ("products", products), ("sales", sales)]:
        print(f"  {name}.csv: {len(df):,} rows")


if __name__ == "__main__":
    main()
