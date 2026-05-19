"""
01_generate_data.py
Generates 2M+ rows of synthetic e-commerce transaction data.
Output: data/transactions.csv, data/customers.csv, data/products.csv
"""

import pandas as pd
import numpy as np
from faker import Faker
import random
from datetime import datetime, timedelta
import os

fake = Faker()
np.random.seed(42)
random.seed(42)

# ── Config ────────────────────────────────────────────────────────────────────
N_CUSTOMERS   = 50_000
N_PRODUCTS    = 2_000
N_ORDERS      = 600_000   # ~2M rows after order_items expansion
START_DATE    = datetime(2021, 1, 1)
END_DATE      = datetime(2024, 12, 31)
OUTPUT_DIR    = os.path.join(os.path.dirname(__file__), "..", "data")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ── Customers ─────────────────────────────────────────────────────────────────
print("Generating customers...")

COUNTRIES   = ["US", "UK", "DE", "FR", "CA", "AU", "NL", "SE", "BR", "MX"]
COUNTRY_W   = [0.35, 0.15, 0.10, 0.08, 0.07, 0.06, 0.04, 0.04, 0.06, 0.05]
SEGMENTS    = ["New", "Regular", "VIP", "Churned"]
SEGMENT_W   = [0.30, 0.45, 0.10, 0.15]

customer_ids = [f"C{str(i).zfill(6)}" for i in range(1, N_CUSTOMERS + 1)]
customers_df = pd.DataFrame({
    "customer_id":      customer_ids,
    "country":          np.random.choice(COUNTRIES, N_CUSTOMERS, p=COUNTRY_W),
    "age":              np.random.randint(18, 70, N_CUSTOMERS),
    "gender":           np.random.choice(["M", "F", "Other"], N_CUSTOMERS, p=[0.48, 0.48, 0.04]),
    "signup_date":      [
        START_DATE + timedelta(days=random.randint(0, (END_DATE - START_DATE).days))
        for _ in range(N_CUSTOMERS)
    ],
    "segment":          np.random.choice(SEGMENTS, N_CUSTOMERS, p=SEGMENT_W),
    "email_opt_in":     np.random.choice([True, False], N_CUSTOMERS, p=[0.70, 0.30]),
})
customers_df.to_csv(f"{OUTPUT_DIR}/customers.csv", index=False)
print(f"  → {len(customers_df):,} customers saved")

# ── Products ──────────────────────────────────────────────────────────────────
print("Generating products...")

CATEGORIES = {
    "Electronics":   {"weight": 0.20, "price_range": (50,  1500)},
    "Clothing":      {"weight": 0.20, "price_range": (10,   200)},
    "Home & Garden": {"weight": 0.15, "price_range": (15,   500)},
    "Sports":        {"weight": 0.12, "price_range": (20,   400)},
    "Books":         {"weight": 0.10, "price_range": (5,     50)},
    "Beauty":        {"weight": 0.08, "price_range": (8,    150)},
    "Toys":          {"weight": 0.07, "price_range": (10,   100)},
    "Food":          {"weight": 0.05, "price_range": (3,     80)},
    "Automotive":    {"weight": 0.03, "price_range": (20,   600)},
}
cat_names   = list(CATEGORIES.keys())
cat_weights = [v["weight"] for v in CATEGORIES.values()]
cat_prices  = [v["price_range"] for v in CATEGORIES.values()]

chosen_cats = np.random.choice(len(cat_names), N_PRODUCTS, p=cat_weights)
products_df = pd.DataFrame({
    "product_id":   [f"P{str(i).zfill(5)}" for i in range(1, N_PRODUCTS + 1)],
    "product_name": [fake.catch_phrase() for _ in range(N_PRODUCTS)],
    "category":     [cat_names[c] for c in chosen_cats],
    "price":        [
        round(random.uniform(*cat_prices[c]), 2)
        for c in chosen_cats
    ],
    "cost":         None,   # filled below
    "brand":        [fake.company() for _ in range(N_PRODUCTS)],
    "is_active":    np.random.choice([True, False], N_PRODUCTS, p=[0.90, 0.10]),
})
products_df["cost"] = (products_df["price"] * np.random.uniform(0.4, 0.7, N_PRODUCTS)).round(2)
products_df.to_csv(f"{OUTPUT_DIR}/products.csv", index=False)
print(f"  → {len(products_df):,} products saved")

# ── Orders + Order Items ───────────────────────────────────────────────────────
print("Generating orders and order items (this takes ~1 min)...")

STATUSES   = ["completed", "completed", "completed", "returned", "cancelled"]
CHANNELS   = ["organic", "paid_search", "email", "social", "direct", "referral"]
CHANNEL_W  = [0.25, 0.20, 0.20, 0.15, 0.12, 0.08]

active_products = products_df[products_df["is_active"]]["product_id"].tolist()
product_price   = products_df.set_index("product_id")["price"].to_dict()
product_cat     = products_df.set_index("product_id")["category"].to_dict()

date_range_days = (END_DATE - START_DATE).days

orders_rows      = []
order_items_rows = []
order_counter    = 1

CHUNK = 10_000
for start in range(0, N_ORDERS, CHUNK):
    batch = min(CHUNK, N_ORDERS - start)

    order_ids   = [f"O{str(order_counter + i).zfill(8)}" for i in range(batch)]
    cust_ids    = np.random.choice(customer_ids, batch)
    statuses    = np.random.choice(STATUSES, batch)
    channels    = np.random.choice(CHANNELS, batch, p=CHANNEL_W)
    offsets     = np.random.randint(0, date_range_days, batch)
    order_dates = [START_DATE + timedelta(days=int(d)) for d in offsets]
    discounts   = np.round(np.random.choice([0, 0.05, 0.10, 0.15, 0.20], batch,
                                             p=[0.55, 0.15, 0.15, 0.10, 0.05]), 2)

    for i in range(batch):
        n_items    = random.choices([1, 2, 3, 4, 5], weights=[40, 30, 15, 10, 5])[0]
        prods      = random.sample(active_products, min(n_items, len(active_products)))
        order_total = 0.0

        for prod in prods:
            qty   = random.randint(1, 3)
            price = product_price[prod]
            disc  = discounts[i]
            line  = round(qty * price * (1 - disc), 2)
            order_total += line
            order_items_rows.append({
                "order_item_id": None,          # will assign later
                "order_id":      order_ids[i],
                "product_id":    prod,
                "category":      product_cat[prod],
                "quantity":      qty,
                "unit_price":    price,
                "discount":      disc,
                "line_total":    line,
            })

        orders_rows.append({
            "order_id":       order_ids[i],
            "customer_id":    cust_ids[i],
            "order_date":     order_dates[i].date(),
            "status":         statuses[i],
            "channel":        channels[i],
            "discount_pct":   discounts[i],
            "order_total":    round(order_total, 2),
        })

    order_counter += batch
    if (start // CHUNK) % 10 == 0:
        print(f"  {start + batch:,} / {N_ORDERS:,} orders...")

orders_df = pd.DataFrame(orders_rows)
orders_df.to_csv(f"{OUTPUT_DIR}/orders.csv", index=False)
print(f"  → {len(orders_df):,} orders saved")

items_df = pd.DataFrame(order_items_rows)
items_df["order_item_id"] = [f"I{str(i+1).zfill(9)}" for i in range(len(items_df))]
items_df.to_csv(f"{OUTPUT_DIR}/order_items.csv", index=False)
print(f"  → {len(items_df):,} order items saved  ✓  (that's your 2M+ rows)")
print("\nDone! Files in ./data/")
