"""
03_rfm_segmentation.py
Calculates RFM scores from PostgreSQL, applies K-Means clustering,
writes results back to DB table rfm_segments, and exports to CSV.
"""

import os
import pandas as pd
import numpy as np
import psycopg2
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import warnings
warnings.filterwarnings("ignore")

DB_CONFIG = {
    "host":     os.getenv("DB_HOST",  "localhost"),
    "port":     int(os.getenv("DB_PORT",  5432)),
    "dbname":   os.getenv("DB_NAME",  "ecommerce"),
    "user":     os.getenv("DB_USER",  "postgres"),
    "password": os.getenv("DB_PASS",  "postgres"),
}

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data")

RFM_QUERY = """
WITH base AS (
    SELECT
        o.customer_id,
        MAX(o.order_date)                                AS last_order_date,
        COUNT(DISTINCT o.order_id)                       AS frequency,
        SUM(CASE WHEN o.status = 'completed'
                 THEN o.order_total ELSE 0 END)          AS monetary
    FROM orders o
    WHERE o.status != 'cancelled'
    GROUP BY o.customer_id
),
snapshot AS (
    SELECT MAX(order_date) AS ref_date FROM orders
)
SELECT
    b.customer_id,
    (s.ref_date - b.last_order_date)  AS recency_days,
    b.frequency,
    ROUND(b.monetary::numeric, 2)     AS monetary
FROM base b, snapshot s
WHERE b.monetary > 0
"""

SEGMENT_NAMES = {
    0: "Champions",
    1: "Loyal",
    2: "At Risk",
    3: "Hibernating",
    4: "Promising",
}

def score_quintile(series: pd.Series, ascending=True) -> pd.Series:
    """Convert a numeric series to 1-5 quintile scores."""
    labels = [1, 2, 3, 4, 5] if ascending else [5, 4, 3, 2, 1]
    return pd.qcut(series, q=5, labels=labels, duplicates="drop").astype(int)

def main():
    print("Connecting to PostgreSQL...")
    conn = psycopg2.connect(**DB_CONFIG)

    # ── 1. Pull RFM data ──────────────────────────────────────────────────────
    print("Calculating RFM metrics...")
    rfm = pd.read_sql(RFM_QUERY, conn)
    print(f"  → {len(rfm):,} customers with valid orders")

    # ── 2. RFM Scores (1-5) ───────────────────────────────────────────────────
    # Recency:  lower days = better  → ascending=False (5 = most recent)
    # Frequency & Monetary: higher = better → ascending=True
    rfm["R"] = score_quintile(rfm["recency_days"],  ascending=False)
    rfm["F"] = score_quintile(rfm["frequency"],     ascending=True)
    rfm["M"] = score_quintile(rfm["monetary"],      ascending=True)
    rfm["rfm_score"] = rfm["R"] * 100 + rfm["F"] * 10 + rfm["M"]

    # ── 3. K-Means Clustering ─────────────────────────────────────────────────
    print("Running K-Means clustering...")
    features = rfm[["recency_days", "frequency", "monetary"]].copy()
    # Log-transform monetary and frequency to reduce skew
    features["frequency"] = np.log1p(features["frequency"])
    features["monetary"]  = np.log1p(features["monetary"])

    scaler    = StandardScaler()
    X_scaled  = scaler.fit_transform(features)

    # Find optimal k via silhouette
    sil_scores = {}
    for k in range(3, 8):
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = km.fit_predict(X_scaled)
        sil_scores[k] = silhouette_score(X_scaled, labels)
        print(f"  k={k}  silhouette={sil_scores[k]:.4f}")

    best_k = max(sil_scores, key=sil_scores.get)
    print(f"  → Best k = {best_k}")

    # Final clustering
    km_final = KMeans(n_clusters=best_k, random_state=42, n_init=10)
    rfm["cluster"] = km_final.fit_predict(X_scaled)

    # ── 4. Label clusters by mean RFM score ───────────────────────────────────
    cluster_means = rfm.groupby("cluster")["rfm_score"].mean().sort_values(ascending=False)
    cluster_rank  = {cid: rank for rank, cid in enumerate(cluster_means.index)}
    name_map      = {cid: SEGMENT_NAMES.get(rank, f"Segment {rank}")
                     for cid, rank in cluster_rank.items()}
    rfm["segment_name"] = rfm["cluster"].map(name_map)

    # ── 5. Summary stats ──────────────────────────────────────────────────────
    summary = rfm.groupby("segment_name").agg(
        customers    = ("customer_id",   "count"),
        avg_recency  = ("recency_days",  "mean"),
        avg_frequency= ("frequency",     "mean"),
        avg_monetary = ("monetary",      "mean"),
        total_revenue= ("monetary",      "sum"),
    ).round(1)
    summary["revenue_share_pct"] = (summary["total_revenue"] /
                                     summary["total_revenue"].sum() * 100).round(1)
    print("\nSegment Summary:")
    print(summary.to_string())

    # ── 6. Write back to PostgreSQL ───────────────────────────────────────────
    print("\nWriting rfm_segments table to PostgreSQL...")
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS rfm_segments")
    cur.execute("""
        CREATE TABLE rfm_segments (
            customer_id    VARCHAR(10) PRIMARY KEY,
            recency_days   INTEGER,
            frequency      INTEGER,
            monetary       NUMERIC(12,2),
            r_score        SMALLINT,
            f_score        SMALLINT,
            m_score        SMALLINT,
            rfm_score      INTEGER,
            cluster        SMALLINT,
            segment_name   VARCHAR(30)
        )
    """)
    conn.commit()

    from io import StringIO
    out = rfm[["customer_id","recency_days","frequency","monetary",
               "R","F","M","rfm_score","cluster","segment_name"]].copy()
    out.columns = ["customer_id","recency_days","frequency","monetary",
                   "r_score","f_score","m_score","rfm_score","cluster","segment_name"]
    buf = StringIO()
    out.to_csv(buf, index=False, header=False)
    buf.seek(0)
    cur.copy_expert("COPY rfm_segments FROM STDIN WITH (FORMAT CSV)", buf)
    conn.commit()
    cur.close()
    print("  ✓ rfm_segments table created")

    # ── 7. Export CSV ─────────────────────────────────────────────────────────
    out.to_csv(f"{OUTPUT_DIR}/rfm_segments.csv", index=False)
    print(f"  ✓ Saved to data/rfm_segments.csv")

    # ── 8. Quick visualisation ────────────────────────────────────────────────
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    fig.suptitle("RFM Cluster Distributions", fontsize=14)

    for ax, col, label in zip(axes,
                               ["recency_days", "frequency", "monetary"],
                               ["Recency (days)", "Frequency (orders)", "Monetary ($)"]):
        for seg in rfm["segment_name"].unique():
            subset = rfm[rfm["segment_name"] == seg][col]
            subset.plot.kde(ax=ax, label=seg)
        ax.set_title(label)
        ax.set_xlabel(label)
        ax.legend(fontsize=7)

    plt.tight_layout()
    fig_path = f"{OUTPUT_DIR}/rfm_cluster_distributions.png"
    plt.savefig(fig_path, dpi=120)
    print(f"  ✓ Plot saved to {fig_path}")

    conn.close()
    print("\nRFM segmentation complete ✓")

if __name__ == "__main__":
    main()
