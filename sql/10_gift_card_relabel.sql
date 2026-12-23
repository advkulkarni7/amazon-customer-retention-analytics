-- 10_gift_card_relabel.sql
-- Phase 3: what the gift-card label rule (decision D-035) moves. For each
-- delivered label that loses records to the gift-card category: records,
-- spending and shoppers moved, panel membership on both label versions, and the
-- raw holiday index of that label before and after (Nov-Dec purchase-days per
-- day / Jan-Oct purchase-days per day, seasonality years pooled).
--
-- Parameters: run_id, seasonality_years (SQL list), holiday_months (SQL list),
-- gift_card_categories (SQL list).

DELETE FROM meta.gift_card_relabel WHERE run_id = '${run_id}';

INSERT INTO meta.gift_card_relabel
WITH calendar AS (
    SELECT
        COUNT(*) FILTER (WHERE is_holiday_period)      AS holiday_days,
        COUNT(*) FILTER (WHERE NOT is_holiday_period)  AS other_days
    FROM core.dim_date
    WHERE year IN ${seasonality_years}
),
label_days AS (
    SELECT DISTINCT 'source' AS label_version, source_category AS category, customer_id, order_date
    FROM core.fact_purchases
    WHERE source_category IS NOT NULL AND YEAR(order_date) IN ${seasonality_years}
    UNION ALL
    SELECT DISTINCT 'analysis', category, customer_id, order_date
    FROM core.fact_purchases
    WHERE category IS NOT NULL AND YEAR(order_date) IN ${seasonality_years}
),
holiday_index AS (
    SELECT
        d.label_version,
        d.category,
        (COUNT(*) FILTER (WHERE MONTH(d.order_date) IN ${holiday_months}) / c.holiday_days)
        / NULLIF(COUNT(*) FILTER (WHERE MONTH(d.order_date) NOT IN ${holiday_months}) / c.other_days, 0)
            AS holiday_index
    FROM label_days AS d
    CROSS JOIN calendar AS c
    GROUP BY d.label_version, d.category, c.holiday_days, c.other_days
),
moved AS (
    SELECT source_category, COUNT(*) AS records, SUM(purchase_value) AS spending,
           COUNT(DISTINCT customer_id) AS shoppers
    FROM core.fact_purchases
    WHERE category IS DISTINCT FROM source_category
    GROUP BY source_category
),
source_totals AS (
    SELECT source_category, COUNT(*) AS records
    FROM core.fact_purchases
    GROUP BY source_category
)
SELECT
    '${run_id}',
    m.source_category,
    m.source_category IN ${gift_card_categories},
    m.records,
    m.spending,
    m.shoppers,
    t.records,
    ps.is_panel,
    pa.is_panel,
    hs.holiday_index,
    ha.holiday_index
FROM moved AS m
JOIN source_totals AS t USING (source_category)
LEFT JOIN core.category_panel AS ps ON ps.label_version = 'source'   AND ps.category = m.source_category
LEFT JOIN core.category_panel AS pa ON pa.label_version = 'analysis' AND pa.category = m.source_category
LEFT JOIN holiday_index AS hs ON hs.label_version = 'source'   AND hs.category = m.source_category
LEFT JOIN holiday_index AS ha ON ha.label_version = 'analysis' AND ha.category = m.source_category;
