-- 12_category_typology.sql
-- Phase 3: category typology (decision D-006, amendment A1). Every measure uses
-- purchases on or before data_end (2021-10-31) only, so the typology can be
-- frozen before any 2021 snapshot outcome (November 2021 onward) is calculated.
-- Analysis labels (gift-card candidates under one gift-card category, D-035).
--
-- Measures per category (categories with at least min_shoppers shoppers):
--   repeat_share         shoppers with two or more purchase-days in the category / shoppers
--   median_gap_customer  median over repeat shoppers of each shopper's median gap (days)
--   median_gap_interval  median over all gaps between consecutive purchase-days
--   same_product_share   repeat purchase-days on which the shopper rebought a product
--                        bought earlier in the category / repeat purchase-days with a
--                        known product ID (repeats before November 2021 only, A1)
--   holiday_index_raw    Nov-Dec purchase-days per day / Jan-Oct purchase-days per day,
--                        holiday seasons in config pooled (complete years before data_end)
--   holiday_index_panel_adjusted  raw index / the same index pooled over the typology
--                        reference panel (panel rules applied to complete years before data_end)
-- Gap statistics need at least min_repeat_shoppers repeat shoppers.
--
-- Parameters: data_end, holiday_seasons, holiday_months, reference_panel_years,
-- reference_panel_year_count, min_shoppers_per_year, min_multi_year_shoppers,
-- min_shoppers, min_repeat_shoppers.

CREATE OR REPLACE TABLE core.category_type_metrics AS
WITH history AS (
    SELECT customer_id, category, order_date
    FROM core.fact_customer_category_day
    WHERE order_date <= DATE '${data_end}'
),
gaps AS (
    SELECT
        customer_id,
        category,
        order_date,
        DATE_DIFF('day', LAG(order_date) OVER (PARTITION BY customer_id, category ORDER BY order_date), order_date) AS gap_days
    FROM history
),
shopper AS (
    SELECT customer_id, category, COUNT(*) AS purchase_days, MEDIAN(gap_days) AS median_gap
    FROM gaps
    GROUP BY customer_id, category
),
category_shoppers AS (
    SELECT
        category,
        COUNT(*)                                          AS shoppers,
        COUNT(*) FILTER (WHERE purchase_days >= 2)        AS repeat_shoppers,
        MEDIAN(median_gap) FILTER (WHERE purchase_days >= 2) AS median_gap_customer
    FROM shopper
    GROUP BY category
),
category_gaps AS (
    SELECT category, MEDIAN(gap_days) AS median_gap_interval, COUNT(gap_days) AS gaps
    FROM gaps
    GROUP BY category
),
-- Same-product repeats: first date each shopper bought each product in the category.
product_history AS (
    SELECT customer_id, category, product_id, order_date
    FROM core.fact_purchases
    WHERE order_date <= DATE '${data_end}' AND category IS NOT NULL AND product_id IS NOT NULL
),
first_product AS (
    SELECT customer_id, category, product_id, MIN(order_date) AS first_date
    FROM product_history
    GROUP BY customer_id, category, product_id
),
first_category_day AS (
    SELECT customer_id, category, MIN(order_date) AS first_date
    FROM history
    GROUP BY customer_id, category
),
repeat_days AS (
    SELECT
        p.customer_id,
        p.category,
        p.order_date,
        BOOL_OR(fp.first_date < p.order_date) AS rebought_earlier_product
    FROM product_history AS p
    JOIN first_category_day AS fc USING (customer_id, category)
    JOIN first_product AS fp USING (customer_id, category, product_id)
    WHERE p.order_date > fc.first_date
    GROUP BY p.customer_id, p.category, p.order_date
),
same_product AS (
    SELECT
        category,
        COUNT(*)                                        AS repeat_days_with_product,
        COUNT(*) FILTER (WHERE rebought_earlier_product) AS same_product_repeat_days
    FROM repeat_days
    GROUP BY category
),
-- Holiday index on complete holiday seasons before data_end.
calendar AS (
    SELECT
        COUNT(*) FILTER (WHERE is_holiday_period)      AS holiday_days,
        COUNT(*) FILTER (WHERE NOT is_holiday_period)  AS other_days
    FROM core.dim_date
    WHERE year IN ${holiday_seasons}
),
season_days AS (
    SELECT
        category,
        COUNT(*) FILTER (WHERE MONTH(order_date) IN ${holiday_months})     AS holiday_purchase_days,
        COUNT(*) FILTER (WHERE MONTH(order_date) NOT IN ${holiday_months}) AS other_purchase_days
    FROM history
    WHERE YEAR(order_date) IN ${holiday_seasons}
    GROUP BY category
),
-- Typology reference panel: the panel rules applied to complete years before data_end.
reference_panel AS (
    SELECT category
    FROM (
        SELECT category, YEAR(order_date) AS order_year, COUNT(DISTINCT customer_id) AS shoppers
        FROM history
        WHERE YEAR(order_date) IN ${reference_panel_years}
        GROUP BY category, order_year
    )
    GROUP BY category
    HAVING COUNT(*) FILTER (WHERE shoppers >= ${min_shoppers_per_year}) = ${reference_panel_year_count}
    INTERSECT
    SELECT category
    FROM (
        SELECT category, customer_id, COUNT(DISTINCT YEAR(order_date)) AS purchase_years
        FROM history
        GROUP BY category, customer_id
    )
    GROUP BY category
    HAVING COUNT(*) FILTER (WHERE purchase_years >= 2) >= ${min_multi_year_shoppers}
),
panel_index AS (
    SELECT (SUM(s.holiday_purchase_days) / c.holiday_days) / (SUM(s.other_purchase_days) / c.other_days) AS value
    FROM season_days AS s
    CROSS JOIN calendar AS c
    WHERE s.category IN (SELECT category FROM reference_panel)
    GROUP BY c.holiday_days, c.other_days
)
SELECT
    cs.category,
    cs.shoppers,
    cs.repeat_shoppers,
    cs.repeat_shoppers / cs.shoppers                                   AS repeat_share,
    CASE WHEN cs.repeat_shoppers >= ${min_repeat_shoppers} THEN cs.median_gap_customer END  AS median_gap_customer,
    CASE WHEN cs.repeat_shoppers >= ${min_repeat_shoppers} THEN cg.median_gap_interval END  AS median_gap_interval,
    sp.repeat_days_with_product,
    sp.same_product_repeat_days / NULLIF(sp.repeat_days_with_product, 0)  AS same_product_share,
    sd.holiday_purchase_days,
    sd.other_purchase_days,
    (sd.holiday_purchase_days / c.holiday_days) / NULLIF(sd.other_purchase_days / c.other_days, 0)  AS holiday_index_raw,
    (sd.holiday_purchase_days / c.holiday_days) / NULLIF(sd.other_purchase_days / c.other_days, 0)
        / (SELECT value FROM panel_index)                               AS holiday_index_panel_adjusted,
    (SELECT value FROM panel_index)                                     AS reference_panel_holiday_index,
    cs.category IN (SELECT category FROM reference_panel)               AS in_reference_panel
FROM category_shoppers AS cs
LEFT JOIN category_gaps AS cg USING (category)
LEFT JOIN same_product AS sp USING (category)
LEFT JOIN season_days AS sd USING (category)
CROSS JOIN calendar AS c
WHERE cs.shoppers >= ${min_shoppers}
ORDER BY cs.category;
