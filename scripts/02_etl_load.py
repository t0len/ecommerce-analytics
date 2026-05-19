"""
02_etl_load.py
Loads generated CSV files into PostgreSQL (creates schema first).
Uses psycopg2 + COPY for fast bulk insert.

Usage:
    python 02_etl_load.py
    # or override connection via env vars:
    DB_HOST=localhost DB_PORT=5432 DB_NAME=ecommerce DB_USER=postgres DB_PASS=secret python 02_etl_load.py
"""

import os
import time
import psycopg2
from psycopg2 import sql
import pandas as pd
from io import StringIO

# ── Connection ────────────────────────────────────────────────────────────────
DB_CONFIG = {
    "host":     os.getenv("DB_HOST",  "localhost"),
    "port":     int(os.getenv("DB_PORT",  5432)),
    "dbname":   os.getenv("DB_NAME",  "ecommerce"),
    "user":     os.getenv("DB_USER",  "postgres"),
    "password": os.getenv("DB_PASS",  "postgres"),
}

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")

SCHEMA_SQL = """
-- Drop & recreate for clean reload
DROP TABLE IF EXISTS order_items CASCADE;
DROP TABLE IF EXISTS orders      CASCADE;
DROP TABLE IF EXISTS products    CASCADE;
DROP TABLE IF EXISTS customers   CASCADE;

CREATE TABLE customers (
    customer_id   VARCHAR(10)  PRIMARY KEY,
    country       CHAR(2)      NOT NULL,
    age           SMALLINT,
    gender        VARCHAR(10),
    signup_date   DATE,
    segment       VARCHAR(20),
    email_opt_in  BOOLEAN
);

CREATE TABLE products (
    product_id   VARCHAR(8)    PRIMARY KEY,
    product_name VARCHAR(200),
    category     VARCHAR(50),
    price        NUMERIC(10,2),
    cost         NUMERIC(10,2),
    brand        VARCHAR(100),
    is_active    BOOLEAN
);

CREATE TABLE orders (
    order_id      VARCHAR(10)  PRIMARY KEY,
    customer_id   VARCHAR(10)  REFERENCES customers(customer_id),
    order_date    DATE         NOT NULL,
    status        VARCHAR(20),
    channel       VARCHAR(30),
    discount_pct  NUMERIC(5,2),
    order_total   NUMERIC(12,2)
);

CREATE TABLE order_items (
    order_item_id  VARCHAR(12) PRIMARY KEY,
    order_id       VARCHAR(10) REFERENCES orders(order_id),
    product_id     VARCHAR(8)  REFERENCES products(product_id),
    category       VARCHAR(50),
    quantity       SMALLINT,
    unit_price     NUMERIC(10,2),
    discount       NUMERIC(5,2),
    line_total     NUMERIC(12,2)
);

-- Indexes for analytical queries
CREATE INDEX idx_orders_customer    ON orders(customer_id);
CREATE INDEX idx_orders_date        ON orders(order_date);
CREATE INDEX idx_orders_status      ON orders(status);
CREATE INDEX idx_items_order        ON order_items(order_id);
CREATE INDEX idx_items_product      ON order_items(product_id);
CREATE INDEX idx_items_category     ON order_items(category);
"""

def copy_from_df(cursor, df: pd.DataFrame, table: str):
    """Fast bulk insert via COPY."""
    buffer = StringIO()
    df.to_csv(buffer, index=False, header=False, na_rep="\\N")
    buffer.seek(0)
    cursor.copy_expert(
        f"COPY {table} FROM STDIN WITH (FORMAT CSV, NULL '\\N')",
        buffer
    )

def main():
    print("Connecting to PostgreSQL...")
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False
    cur = conn.cursor()

    # Create schema
    print("Creating schema...")
    cur.execute(SCHEMA_SQL)
    conn.commit()
    print("  ✓ Schema created")

    tables = [
        ("customers",   "customers.csv",   None),
        ("products",    "products.csv",    None),
        ("orders",      "orders.csv",      None),
        ("order_items", "order_items.csv", ["order_item_id","order_id","product_id",
                                            "category","quantity","unit_price",
                                            "discount","line_total"]),
    ]

    for table, filename, cols in tables:
        path = os.path.join(DATA_DIR, filename)
        print(f"Loading {filename}...")
        t0 = time.time()

        df = pd.read_csv(path)
        if cols:
            df = df[cols]

        # Fix boolean columns for PostgreSQL
        for col in df.columns:
            if df[col].dtype == bool or str(df[col].dtype) == "object":
                if df[col].isin([True, False, "True", "False"]).all():
                    df[col] = df[col].map({True: "t", False: "f",
                                           "True": "t", "False": "f"})

        copy_from_df(cur, df, table)
        conn.commit()
        elapsed = time.time() - t0
        print(f"  ✓ {len(df):,} rows → {table}  ({elapsed:.1f}s)")

    # Quick sanity check
    print("\nRow counts:")
    for table, _, _ in tables:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        count = cur.fetchone()[0]
        print(f"  {table:<15} {count:>10,}")

    cur.close()
    conn.close()
    print("\nETL complete ✓")

if __name__ == "__main__":
    main()
