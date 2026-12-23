-- 08_core_model.sql
-- Phase 3: dimensions, the purchase fact and the purchase-day and monthly
-- facts. Built from stg.purchases_valid (valid records in the analysis window)
-- and stg.survey. Grain, keys and permitted aggregations: docs/data_dictionary.md.
--
-- Category labels (decision D-035): `source_category` is the label as
-- delivered (kept unchanged, as in the raw and staging layers). `category` is
-- the analysis label: every gift-card candidate that has a label is counted
-- under the single gift-card category, so mislabelled gift cards do not
-- inflate other categories. Gift-card candidates without any label stay
-- uncategorized (no imputation, spec Section 6).
--
-- Parameters: gift_card_category, analysis_start, analysis_end, holiday_months.

-- ---------------------------------------------------------------------------
-- Purchase fact: one row per valid source record
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE core.fact_purchases AS
SELECT
    source_row,
    customer_id,
    order_date,
    product_id,
    category                                                     AS source_category,
    CASE WHEN is_gift_card_candidate AND category IS NOT NULL
         THEN '${gift_card_category}' ELSE category END          AS category,
    unit_price,
    quantity,
    purchase_value,
    is_repeated_row,
    repeat_copy_number,
    is_gift_card_candidate,
    is_extreme_quantity,
    is_abnormal_price
FROM stg.purchases_valid
ORDER BY source_row;

-- ---------------------------------------------------------------------------
-- Dimensions
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE core.dim_date AS
SELECT
    CAST(d AS DATE)                                              AS date,
    YEAR(d)                                                      AS year,
    QUARTER(d)                                                   AS quarter,
    MONTH(d)                                                     AS month,
    CAST(DATE_TRUNC('month', d) AS DATE)                         AS month_start,
    DAY(d)                                                       AS day_of_month,
    ISODOW(d)                                                    AS iso_day_of_week,   -- 1 = Monday
    STRFTIME(d, '%A')                                            AS day_name,
    ISODOW(d) >= 6                                               AS is_weekend,
    MONTH(d) IN ${holiday_months}                                AS is_holiday_period,
    DAY(LAST_DAY(d))                                             AS days_in_month
FROM generate_series(DATE '${analysis_start}', DATE '${analysis_end}', INTERVAL 1 DAY) AS t(d);

CREATE OR REPLACE TABLE core.dim_customer AS
WITH activity AS (
    SELECT
        customer_id,
        MIN(order_date)                AS first_purchase_date,
        MAX(order_date)                AS last_purchase_date,
        COUNT(*)                       AS valid_records,
        COUNT(DISTINCT order_date)     AS purchase_days
    FROM core.fact_purchases
    GROUP BY customer_id
),
everyone AS (
    SELECT customer_id FROM stg.survey WHERE customer_id IS NOT NULL
    UNION
    SELECT customer_id FROM activity
)
SELECT
    e.customer_id,
    s.account_sharing,
    s.household_size,
    s.shopping_frequency,
    s.state,
    s.age_group,
    s.income_bracket,
    s.education,
    s.is_shared_account,
    s.customer_id IS NOT NULL                    AS in_survey,
    a.customer_id IS NOT NULL                    AS has_valid_purchase,
    a.first_purchase_date,
    a.last_purchase_date,
    YEAR(a.first_purchase_date)                  AS first_observed_year,
    COALESCE(a.valid_records, 0)                 AS valid_records,
    COALESCE(a.purchase_days, 0)                 AS purchase_days
FROM everyone AS e
LEFT JOIN stg.survey AS s USING (customer_id)
LEFT JOIN activity AS a USING (customer_id)
ORDER BY e.customer_id;

-- Products: no single category is forced onto a product (spec Section 6).
CREATE OR REPLACE TABLE core.dim_product AS
SELECT
    product_id,
    MIN(order_date)                      AS first_purchase_date,
    MAX(order_date)                      AS last_purchase_date,
    COUNT(*)                             AS valid_records,
    COUNT(DISTINCT customer_id)          AS shoppers,
    COUNT(DISTINCT category)             AS analysis_categories,
    COUNT(DISTINCT source_category)      AS source_categories
FROM core.fact_purchases
WHERE product_id IS NOT NULL
GROUP BY product_id
ORDER BY product_id;

-- ---------------------------------------------------------------------------
-- Purchase-day facts (no order IDs: the purchase-day is the order-level grain)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE core.fact_customer_day AS
SELECT
    customer_id,
    order_date,
    COUNT(*)                                                      AS records,
    SUM(quantity)                                                 AS units,
    SUM(purchase_value)                                           AS spending,
    COUNT(DISTINCT category)                                      AS named_categories,
    BOOL_OR(category IS NULL)                                     AS has_uncategorized,
    COALESCE(SUM(purchase_value) FILTER (WHERE is_gift_card_candidate), 0) AS gift_card_spending
FROM core.fact_purchases
GROUP BY customer_id, order_date
ORDER BY customer_id, order_date;

CREATE OR REPLACE TABLE core.fact_customer_category_day AS
SELECT
    customer_id,
    category,
    order_date,
    COUNT(*)             AS records,
    SUM(quantity)        AS units,
    SUM(purchase_value)  AS spending
FROM core.fact_purchases
WHERE category IS NOT NULL
GROUP BY customer_id, category, order_date
ORDER BY customer_id, category, order_date;

CREATE OR REPLACE TABLE core.fact_customer_product_day AS
SELECT
    customer_id,
    product_id,
    order_date,
    COUNT(*)             AS records,
    SUM(quantity)        AS units,
    SUM(purchase_value)  AS spending
FROM core.fact_purchases
WHERE product_id IS NOT NULL
GROUP BY customer_id, product_id, order_date
ORDER BY customer_id, product_id, order_date;

-- ---------------------------------------------------------------------------
-- Monthly grids with zero months filled. Every participant exported their
-- history from 2018-01-01 to the day they took part (after the window), so
-- every month of the window is observed: an empty month is a true zero.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE core.fact_customer_month AS
WITH months AS (
    SELECT DISTINCT month_start FROM core.dim_date
),
customers AS (
    SELECT customer_id FROM core.dim_customer WHERE has_valid_purchase
),
monthly AS (
    SELECT
        customer_id,
        CAST(DATE_TRUNC('month', order_date) AS DATE)  AS month_start,
        COUNT(*)                                       AS purchase_days,
        SUM(records)                                   AS records,
        SUM(units)                                     AS units,
        SUM(spending)                                  AS spending
    FROM core.fact_customer_day
    GROUP BY 1, 2
),
monthly_categories AS (
    SELECT customer_id, CAST(DATE_TRUNC('month', order_date) AS DATE) AS month_start,
           COUNT(DISTINCT category) AS named_categories
    FROM core.fact_customer_category_day
    GROUP BY 1, 2
)
SELECT
    c.customer_id,
    m.month_start,
    COALESCE(x.purchase_days, 0)            AS purchase_days,
    COALESCE(x.records, 0)                  AS records,
    COALESCE(x.units, 0)                    AS units,
    COALESCE(x.spending, 0)                 AS spending,
    COALESCE(mc.named_categories, 0)        AS named_categories,
    x.customer_id IS NOT NULL               AS is_active
FROM customers AS c
CROSS JOIN months AS m
LEFT JOIN monthly AS x ON x.customer_id = c.customer_id AND x.month_start = m.month_start
LEFT JOIN monthly_categories AS mc ON mc.customer_id = c.customer_id AND mc.month_start = m.month_start
ORDER BY c.customer_id, m.month_start;

CREATE OR REPLACE TABLE core.fact_category_month AS
WITH months AS (
    SELECT DISTINCT month_start FROM core.dim_date
),
categories AS (
    SELECT DISTINCT category FROM core.fact_customer_category_day
),
monthly AS (
    SELECT
        category,
        CAST(DATE_TRUNC('month', order_date) AS DATE)  AS month_start,
        COUNT(*)                                       AS purchase_days,
        COUNT(DISTINCT customer_id)                    AS shoppers,
        SUM(records)                                   AS records,
        SUM(units)                                     AS units,
        SUM(spending)                                  AS spending
    FROM core.fact_customer_category_day
    GROUP BY 1, 2
)
SELECT
    c.category,
    m.month_start,
    COALESCE(x.purchase_days, 0)   AS purchase_days,   -- customer-category purchase-days
    COALESCE(x.shoppers, 0)        AS shoppers,        -- distinct accounts; never add across months
    COALESCE(x.records, 0)         AS records,
    COALESCE(x.units, 0)           AS units,
    COALESCE(x.spending, 0)        AS spending
FROM categories AS c
CROSS JOIN months AS m
LEFT JOIN monthly AS x ON x.category = c.category AND x.month_start = m.month_start
ORDER BY c.category, m.month_start;
