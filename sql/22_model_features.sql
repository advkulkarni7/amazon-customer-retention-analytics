-- 22_model_features.sql
-- Phase 9: model features for every snapshot relationship (spec Section 18).
-- History only: every feature reads purchases on or before the snapshot date
-- (the extended features read the 10 months before the history window).
-- Outcomes stay in outcome.category_outcome and are joined in Python, where the
-- training code refuses any snapshot whose outcome window ends after the
-- evaluation snapshot. Both label versions are built; holiday and active-month
-- counts use each version's own labels.
--
-- Parameters: holiday_months (SQL list), inactive_days.

-- Category purchase-days by label version (one row per customer, category and day).
CREATE OR REPLACE TEMP TABLE model_label_days AS
SELECT 'source' AS label_version, source_category AS category, customer_id, order_date
FROM core.fact_purchases WHERE source_category IS NOT NULL
GROUP BY ALL
UNION ALL
SELECT 'analysis', category, customer_id, order_date
FROM core.fact_purchases WHERE category IS NOT NULL
GROUP BY ALL;

-- Active months and previous-holiday purchase-days in the 12-month history window.
CREATE OR REPLACE TEMP TABLE relationship_history AS
SELECT
    s.snapshot_date, s.label_version, s.customer_id, s.category,
    COUNT(DISTINCT DATE_TRUNC('month', d.order_date))                        AS active_months_12m,
    COUNT(*) FILTER (WHERE MONTH(d.order_date) IN ${holiday_months})          AS holiday_purchase_days
FROM snap.category_snapshot AS s
JOIN snap.snapshot_windows AS w USING (snapshot_date)
JOIN model_label_days AS d
  ON d.label_version = s.label_version AND d.category = s.category AND d.customer_id = s.customer_id
 AND d.order_date BETWEEN w.history_start AND s.snapshot_date
GROUP BY ALL;

-- Category features, computed from the snapshot's own eligible relationships (all shoppers
-- of the category in the 12-month history window).
CREATE OR REPLACE TABLE model.category_features AS
SELECT
    s.snapshot_date, s.label_version, s.category,
    COUNT(*)                                                  AS category_shoppers,
    AVG(s.purchase_days_12m)                                  AS category_avg_purchase_days,
    AVG((s.purchase_days_12m >= 2)::INT)                      AS category_repeat_share,
    SUM(h.holiday_purchase_days) / SUM(s.purchase_days_12m)   AS category_holiday_share
FROM snap.category_snapshot AS s
JOIN relationship_history AS h USING (snapshot_date, label_version, customer_id, category)
GROUP BY ALL;

-- Accounts with an uncategorized purchase in the earlier 10-month window (missingness sensitivity).
CREATE OR REPLACE TEMP TABLE earlier_uncategorized AS
SELECT w.snapshot_date, d.customer_id, BOOL_OR(d.has_uncategorized) AS has_earlier_uncategorized
FROM snap.snapshot_windows AS w
JOIN core.fact_customer_day AS d ON d.order_date >= w.extended_start AND d.order_date < w.history_start
GROUP BY ALL;

CREATE OR REPLACE TABLE model.relationship_features AS
SELECT
    s.snapshot_date, w.snapshot_kind, w.is_scoring_only, s.label_version, s.customer_id, s.category, s.department,
    -- behavioral
    s.recency_days, s.purchase_days_12m, s.spending_12m, s.account_recency_days,
    c.purchase_days_12m                                      AS customer_purchase_days_12m,
    h.active_months_12m,
    -- extended history (NULL where the 22-month window would start before the data)
    s.earlier_purchase_days, s.earlier_spending, s.has_earlier_history,
    CASE WHEN w.extended_start IS NULL THEN NULL
         ELSE COALESCE(e.has_earlier_uncategorized, FALSE) END AS account_earlier_uncategorized,
    -- seasonal
    h.holiday_purchase_days,
    h.holiday_purchase_days > 0                              AS previous_holiday_purchase,
    h.holiday_purchase_days = s.purchase_days_12m            AS holiday_only,
    -- category
    f.category_shoppers, f.category_avg_purchase_days, f.category_repeat_share, f.category_holiday_share,
    -- populations and category sets
    s.recency_days >= ${inactive_days}                       AS is_inactive,
    t.category_type,
    COALESCE(t.category_type = 'replenishable' AND g.category_type = 'replenishable', FALSE)
                                                             AS replenishable_both_gap_measures
FROM snap.category_snapshot AS s
JOIN snap.snapshot_windows AS w USING (snapshot_date)
JOIN snap.customer_snapshot AS c USING (snapshot_date, customer_id)
JOIN relationship_history AS h USING (snapshot_date, label_version, customer_id, category)
JOIN model.category_features AS f USING (snapshot_date, label_version, category)
LEFT JOIN earlier_uncategorized AS e USING (snapshot_date, customer_id)
LEFT JOIN core.category_types AS t USING (category)
LEFT JOIN core.category_types_gap_sensitivity AS g USING (category);
