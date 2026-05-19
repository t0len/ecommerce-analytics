-- =============================================================================
-- ecommerce_analytics — SQL Queries for Power BI & Analysis
-- Run after 02_etl_load.py has populated the tables
-- =============================================================================


-- =============================================================================
-- 1. SALES TRENDS
-- =============================================================================

-- Monthly revenue (completed orders only)
CREATE OR REPLACE VIEW v_monthly_revenue AS
SELECT
    DATE_TRUNC('month', order_date)::DATE  AS month,
    COUNT(DISTINCT order_id)               AS orders,
    COUNT(DISTINCT customer_id)            AS unique_customers,
    ROUND(SUM(order_total)::numeric, 2)    AS revenue,
    ROUND(AVG(order_total)::numeric, 2)    AS avg_order_value
FROM orders
WHERE status = 'completed'
GROUP BY 1
ORDER BY 1;

-- Weekly revenue with MoM growth
CREATE OR REPLACE VIEW v_weekly_revenue AS
WITH weekly AS (
    SELECT
        DATE_TRUNC('week', order_date)::DATE AS week_start,
        SUM(order_total)                     AS revenue
    FROM orders
    WHERE status = 'completed'
    GROUP BY 1
)
SELECT
    week_start,
    ROUND(revenue::numeric, 2)                                         AS revenue,
    ROUND(
        (revenue - LAG(revenue) OVER (ORDER BY week_start))
        / NULLIF(LAG(revenue) OVER (ORDER BY week_start), 0) * 100
    , 2)                                                               AS wow_growth_pct
FROM weekly
ORDER BY week_start;

-- Revenue by channel
CREATE OR REPLACE VIEW v_revenue_by_channel AS
SELECT
    channel,
    COUNT(DISTINCT order_id)               AS orders,
    ROUND(SUM(order_total)::numeric, 2)    AS revenue,
    ROUND(AVG(order_total)::numeric, 2)    AS avg_order_value,
    ROUND(COUNT(DISTINCT order_id)::numeric
          / SUM(COUNT(DISTINCT order_id)) OVER () * 100, 1) AS share_pct
FROM orders
WHERE status = 'completed'
GROUP BY channel
ORDER BY revenue DESC;


-- =============================================================================
-- 2. PRODUCT & CATEGORY ANALYSIS
-- =============================================================================

-- Top products by revenue
CREATE OR REPLACE VIEW v_top_products AS
SELECT
    oi.product_id,
    p.product_name,
    p.category,
    p.brand,
    SUM(oi.quantity)                            AS units_sold,
    ROUND(SUM(oi.line_total)::numeric, 2)       AS revenue,
    ROUND(AVG(oi.unit_price)::numeric, 2)       AS avg_price,
    COUNT(DISTINCT oi.order_id)                 AS orders_containing
FROM order_items oi
JOIN products p    ON p.product_id = oi.product_id
JOIN orders   o    ON o.order_id   = oi.order_id
WHERE o.status = 'completed'
GROUP BY 1, 2, 3, 4
ORDER BY revenue DESC;

-- Category revenue breakdown
CREATE OR REPLACE VIEW v_category_revenue AS
SELECT
    category,
    COUNT(DISTINCT order_id)               AS orders,
    SUM(quantity)                          AS units_sold,
    ROUND(SUM(line_total)::numeric, 2)     AS revenue,
    ROUND(AVG(unit_price)::numeric, 2)     AS avg_unit_price
FROM order_items oi
JOIN orders o USING(order_id)
WHERE o.status = 'completed'
GROUP BY category
ORDER BY revenue DESC;

-- Monthly category trend (for Power BI matrix / line chart)
CREATE OR REPLACE VIEW v_category_monthly AS
SELECT
    DATE_TRUNC('month', o.order_date)::DATE  AS month,
    oi.category,
    ROUND(SUM(oi.line_total)::numeric, 2)    AS revenue
FROM order_items oi
JOIN orders o USING(order_id)
WHERE o.status = 'completed'
GROUP BY 1, 2
ORDER BY 1, 2;


-- =============================================================================
-- 3. BASKET ANALYSIS
-- =============================================================================

-- Average basket size (items per order)
CREATE OR REPLACE VIEW v_basket_stats AS
SELECT
    o.order_id,
    o.order_date,
    o.channel,
    COUNT(oi.order_item_id)            AS item_count,
    SUM(oi.quantity)                   AS total_units,
    ROUND(SUM(oi.line_total)::numeric, 2)  AS basket_value
FROM orders o
JOIN order_items oi USING(order_id)
WHERE o.status = 'completed'
GROUP BY 1, 2, 3;

-- Product co-occurrence (pairs bought together) — top 50
CREATE OR REPLACE VIEW v_product_pairs AS
WITH pairs AS (
    SELECT
        a.product_id  AS product_a,
        b.product_id  AS product_b,
        COUNT(*)      AS co_occurrences
    FROM order_items a
    JOIN order_items b
         ON  a.order_id  = b.order_id
         AND a.product_id < b.product_id
    GROUP BY 1, 2
)
SELECT
    p.product_a,
    pa.product_name  AS name_a,
    pa.category      AS cat_a,
    p.product_b,
    pb.product_name  AS name_b,
    pb.category      AS cat_b,
    p.co_occurrences
FROM pairs p
JOIN products pa ON pa.product_id = p.product_a
JOIN products pb ON pb.product_id = p.product_b
ORDER BY co_occurrences DESC
LIMIT 50;


-- =============================================================================
-- 4. COHORT RETENTION
-- =============================================================================

-- Monthly cohort retention (% of cohort still active N months later)
CREATE OR REPLACE VIEW v_cohort_retention AS
WITH first_order AS (
    SELECT
        customer_id,
        DATE_TRUNC('month', MIN(order_date))::DATE  AS cohort_month
    FROM orders
    WHERE status = 'completed'
    GROUP BY customer_id
),
activity AS (
    SELECT
        o.customer_id,
        DATE_TRUNC('month', o.order_date)::DATE      AS order_month
    FROM orders o
    WHERE o.status = 'completed'
    GROUP BY 1, 2
),
cohort_data AS (
    SELECT
        f.cohort_month,
        a.order_month,
        (DATE_PART('year', a.order_month) - DATE_PART('year', f.cohort_month)) * 12
        + (DATE_PART('month', a.order_month) - DATE_PART('month', f.cohort_month))
        AS month_number,
        COUNT(DISTINCT f.customer_id)  AS active_customers
    FROM first_order f
    JOIN activity a USING(customer_id)
    GROUP BY 1, 2, 3
),
cohort_size AS (
    SELECT cohort_month, COUNT(*) AS cohort_customers
    FROM first_order
    GROUP BY cohort_month
)
SELECT
    cd.cohort_month,
    cs.cohort_customers,
    cd.month_number,
    cd.active_customers,
    ROUND(cd.active_customers::numeric / cs.cohort_customers * 100, 1) AS retention_pct
FROM cohort_data cd
JOIN cohort_size cs USING(cohort_month)
WHERE cd.month_number BETWEEN 0 AND 12
ORDER BY cd.cohort_month, cd.month_number;


-- =============================================================================
-- 5. CUSTOMER SEGMENTATION (RFM — populated by 03_rfm_segmentation.py)
-- =============================================================================

-- Segment overview with demographics
CREATE OR REPLACE VIEW v_rfm_segment_overview AS
SELECT
    r.segment_name,
    COUNT(*)                               AS customers,
    ROUND(AVG(r.recency_days))             AS avg_recency_days,
    ROUND(AVG(r.frequency), 1)             AS avg_frequency,
    ROUND(AVG(r.monetary)::numeric, 2)     AS avg_monetary,
    ROUND(SUM(r.monetary)::numeric, 2)     AS total_revenue,
    ROUND(SUM(r.monetary) /
          SUM(SUM(r.monetary)) OVER () * 100, 1) AS revenue_share_pct,
    ROUND(AVG(c.age), 1)                   AS avg_age
FROM rfm_segments r
JOIN customers    c USING(customer_id)
GROUP BY r.segment_name
ORDER BY total_revenue DESC;

-- RFM by country
CREATE OR REPLACE VIEW v_rfm_by_country AS
SELECT
    c.country,
    r.segment_name,
    COUNT(*)                              AS customers,
    ROUND(SUM(r.monetary)::numeric, 2)   AS total_revenue
FROM rfm_segments r
JOIN customers c USING(customer_id)
GROUP BY 1, 2
ORDER BY 1, 4 DESC;


-- =============================================================================
-- 6. RETURN RATE ANALYSIS
-- =============================================================================

CREATE OR REPLACE VIEW v_return_rates AS
SELECT
    DATE_TRUNC('month', order_date)::DATE AS month,
    channel,
    COUNT(*)                              AS total_orders,
    SUM(CASE WHEN status = 'returned'  THEN 1 ELSE 0 END) AS returned,
    SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) AS cancelled,
    ROUND(SUM(CASE WHEN status = 'returned'  THEN 1.0 ELSE 0 END)
          / COUNT(*) * 100, 2) AS return_rate_pct,
    ROUND(SUM(CASE WHEN status = 'cancelled' THEN 1.0 ELSE 0 END)
          / COUNT(*) * 100, 2) AS cancel_rate_pct
FROM orders
GROUP BY 1, 2
ORDER BY 1, 2;


-- =============================================================================
-- Quick sanity checks (run manually)
-- =============================================================================
/*
SELECT COUNT(*) FROM customers;       -- 50,000
SELECT COUNT(*) FROM products;        -- 2,000
SELECT COUNT(*) FROM orders;          -- ~600,000
SELECT COUNT(*) FROM order_items;     -- ~2,000,000+
SELECT COUNT(*) FROM rfm_segments;    -- populated after script 03

SELECT * FROM v_monthly_revenue       LIMIT 6;
SELECT * FROM v_category_revenue;
SELECT * FROM v_cohort_retention      LIMIT 24;
SELECT * FROM v_rfm_segment_overview;
*/
