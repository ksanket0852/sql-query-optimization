-- =====================================================================
-- create_tables.sql
-- Schema for the SQL Query Optimization project.
-- Run this once against a fresh database before loading data.
-- =====================================================================

DROP TABLE IF EXISTS sales;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id INTEGER PRIMARY KEY,
    name        VARCHAR(100) NOT NULL,
    city        VARCHAR(100),
    state       VARCHAR(50),
    join_date   DATE
);

CREATE TABLE products (
    product_id   INTEGER PRIMARY KEY,
    product_name VARCHAR(150) NOT NULL,
    category     VARCHAR(50),
    price        NUMERIC(10, 2) NOT NULL
);

-- No foreign keys on purpose: this table is loaded with millions of rows
-- via COPY, and FK checks on every row would slow the initial bulk load.
-- Referential integrity is enforced at the application/ETL layer instead,
-- which mirrors how large fact tables are commonly loaded in practice
-- (and how Teradata fastload/tpt pipelines typically operate).
CREATE TABLE sales (
    sale_id      BIGINT PRIMARY KEY,
    customer_id  INTEGER NOT NULL,
    product_id   INTEGER NOT NULL,
    order_date   DATE NOT NULL,
    quantity     INTEGER NOT NULL,
    sales_amount NUMERIC(12, 2) NOT NULL
);
