-- 17_snapshots.sql
-- Phase 6: historical snapshots (spec Sections 11-14). Feature tables (schema
-- snap) read only purchases on or before the snapshot date; outcome tables
-- (schema outcome) read only purchases after it. Scoring-only snapshots (October
-- 2022) have features but no outcomes.
--
-- Windows (from config via src/calendar_windows.py):
--   history   the 12 calendar months ending on the snapshot date
--   extended  the 22 calendar months ending on it (NULL when it would start before
--             the data, e.g. September 2019)
--   rhythm    the window for personal purchase rhythm: extended, else history (D-014)
--   outcome   the 12 calendar months after the snapshot (366 days when they contain
--             February 29); outcome_365_end is the exact 365-day alternative
-- Customer eligibility: at least one purchase in the history window. Category
-- eligibility: at least min_shoppers distinct shoppers in the history window.
-- Inactive at T: recency (days since the last purchase) >= T.
--
-- Both label versions: 'source' (delivered labels; the reference figures) and
-- 'analysis' (gift cards under one category, D-035).
--
-- Parameters: windows (VALUES list), min_shoppers, rhythm_min_purchase_days,
-- rhythm_sensitivity_min_purchase_days, min_repeat_shoppers, holiday_months.

CREATE OR REPLACE TABLE snap.snapshot_windows AS
SELECT * FROM (VALUES ${windows}) AS t(snapshot_date, snapshot_kind, history_start, extended_start, rhythm_start,
                                       outcome_end, outcome_365_end, is_scoring_only);

-- Customer-category purchase-days with spending, both label versions (local only).
CREATE OR REPLACE TEMP TABLE snapshot_category_days AS
WITH labelled AS (
    SELECT 'source' AS label_version, source_category AS category, customer_id, order_date, purchase_value
    FROM core.fact_purchases WHERE source_category IS NOT NULL
    UNION ALL
    SELECT 'analysis', category, customer_id, order_date, purchase_value
    FROM core.fact_purchases WHERE category IS NOT NULL
)
SELECT label_version, category, customer_id, order_date, SUM(purchase_value) AS spending,
       LAG(order_date) OVER (PARTITION BY label_version, category, customer_id ORDER BY order_date) AS previous_date
FROM labelled
GROUP BY label_version, category, customer_id, order_date;

-- ---------------------------------------------------------------------------
-- History side
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE snap.eligible_categories AS
SELECT w.snapshot_date, d.label_version, d.category, COUNT(DISTINCT d.customer_id) AS shoppers
FROM snap.snapshot_windows AS w
JOIN snapshot_category_days AS d ON d.order_date BETWEEN w.history_start AND w.snapshot_date
GROUP BY w.snapshot_date, d.label_version, d.category
HAVING COUNT(DISTINCT d.customer_id) >= ${min_shoppers};

-- Category, department and overall purchase rhythm from every gap that ends on or
-- before the snapshot (history only). The category value is used when the category
-- has at least min_repeat_shoppers repeat shoppers, else the department, else overall.
CREATE OR REPLACE TABLE snap.category_rhythm AS
WITH gaps AS (
    SELECT w.snapshot_date, d.label_version, d.category, d.customer_id,
           DATE_DIFF('day', d.previous_date, d.order_date) AS gap_days
    FROM snap.snapshot_windows AS w
    JOIN snapshot_category_days AS d ON d.previous_date IS NOT NULL AND d.order_date <= w.snapshot_date
),
departments AS (
    SELECT category, department FROM core.dim_category
),
by_category AS (
    SELECT snapshot_date, label_version, category, COUNT(DISTINCT customer_id) AS repeat_shoppers,
           MEDIAN(gap_days) AS median_gap, QUANTILE_CONT(gap_days, 0.75) AS p75_gap
    FROM gaps GROUP BY 1, 2, 3
),
by_department AS (
    SELECT g.snapshot_date, g.label_version, d.department, COUNT(DISTINCT g.customer_id) AS repeat_shoppers,
           MEDIAN(g.gap_days) AS median_gap, QUANTILE_CONT(g.gap_days, 0.75) AS p75_gap
    FROM gaps AS g JOIN departments AS d USING (category) GROUP BY 1, 2, 3
),
overall AS (
    SELECT snapshot_date, label_version, MEDIAN(gap_days) AS median_gap, QUANTILE_CONT(gap_days, 0.75) AS p75_gap
    FROM gaps GROUP BY 1, 2
)
SELECT
    e.snapshot_date, e.label_version, e.category,
    c.repeat_shoppers,
    CASE WHEN c.repeat_shoppers >= ${min_repeat_shoppers} THEN 'category'
         WHEN dp.repeat_shoppers >= ${min_repeat_shoppers} THEN 'department'
         ELSE 'overall' END                                                       AS rhythm_basis,
    CASE WHEN c.repeat_shoppers >= ${min_repeat_shoppers} THEN c.median_gap
         WHEN dp.repeat_shoppers >= ${min_repeat_shoppers} THEN dp.median_gap
         ELSE o.median_gap END                                                    AS median_gap,
    CASE WHEN c.repeat_shoppers >= ${min_repeat_shoppers} THEN c.p75_gap
         WHEN dp.repeat_shoppers >= ${min_repeat_shoppers} THEN dp.p75_gap
         ELSE o.p75_gap END                                                       AS p75_gap,
    dm.department
FROM snap.eligible_categories AS e
LEFT JOIN by_category AS c USING (snapshot_date, label_version, category)
LEFT JOIN departments AS dm ON dm.category = e.category
LEFT JOIN by_department AS dp ON dp.snapshot_date = e.snapshot_date AND dp.label_version = e.label_version
                             AND dp.department = dm.department
JOIN overall AS o ON o.snapshot_date = e.snapshot_date AND o.label_version = e.label_version;

-- Customer snapshot: accounts with a purchase in the history window.
CREATE OR REPLACE TABLE snap.customer_snapshot AS
SELECT
    w.snapshot_date,
    d.customer_id,
    COUNT(*) FILTER (WHERE d.order_date >= w.history_start)                       AS purchase_days_12m,
    SUM(d.spending) FILTER (WHERE d.order_date >= w.history_start)                AS spending_12m,
    MAX(d.order_date)                                                             AS last_purchase_date,
    DATE_DIFF('day', MAX(d.order_date), w.snapshot_date)                          AS recency_days,
    CASE WHEN w.extended_start IS NOT NULL THEN
        COUNT(*) FILTER (WHERE d.order_date >= w.extended_start) END              AS purchase_days_22m
FROM snap.snapshot_windows AS w
JOIN core.fact_customer_day AS d ON d.order_date <= w.snapshot_date AND d.order_date >= COALESCE(w.extended_start, w.history_start)
GROUP BY w.snapshot_date, w.history_start, w.extended_start, d.customer_id
HAVING COUNT(*) FILTER (WHERE d.order_date >= w.history_start) > 0;

-- Relationship snapshot: eligible customer x category relationships.
CREATE OR REPLACE TABLE snap.category_snapshot AS
WITH history AS (
    SELECT
        w.snapshot_date, d.label_version, d.customer_id, d.category,
        COUNT(*) FILTER (WHERE d.order_date >= w.history_start)                               AS purchase_days_12m,
        SUM(d.spending) FILTER (WHERE d.order_date >= w.history_start)                        AS spending_12m,
        MAX(d.order_date)                                                                     AS last_purchase_date,
        CASE WHEN w.extended_start IS NOT NULL THEN COUNT(*) FILTER (
            WHERE d.order_date >= w.extended_start AND d.order_date < w.history_start) END    AS earlier_purchase_days,
        CASE WHEN w.extended_start IS NOT NULL THEN COALESCE(SUM(d.spending) FILTER (
            WHERE d.order_date >= w.extended_start AND d.order_date < w.history_start), 0) END AS earlier_spending,
        COUNT(DISTINCT YEAR(d.order_date)) FILTER (WHERE d.order_date < w.history_start)      AS previous_purchase_years,
        BOOL_OR(d.previous_date IS NOT NULL AND d.order_date >= w.rhythm_start
                AND DATE_DIFF('day', d.previous_date, d.order_date) >= ${reactivation_min_gap_days})
                                                                                              AS reactivated_in_rhythm_window,
        COUNT(*) FILTER (WHERE d.order_date >= w.rhythm_start)                                AS rhythm_purchase_days,
        MEDIAN(DATE_DIFF('day', d.previous_date, d.order_date)) FILTER (
            WHERE d.previous_date >= w.rhythm_start)                                          AS rhythm_median_gap,
        COUNT(DISTINCT DATE_TRUNC('month', d.order_date)) FILTER (WHERE d.order_date >= w.rhythm_start) AS rhythm_active_months
    FROM snap.snapshot_windows AS w
    JOIN snapshot_category_days AS d ON d.order_date <= w.snapshot_date
    GROUP BY w.snapshot_date, w.history_start, w.extended_start, w.rhythm_start, d.label_version, d.customer_id, d.category
    HAVING COUNT(*) FILTER (WHERE d.order_date >= w.history_start) > 0
)
SELECT
    h.snapshot_date, h.label_version, h.customer_id, h.category,
    h.purchase_days_12m, h.spending_12m, h.last_purchase_date,
    DATE_DIFF('day', h.last_purchase_date, h.snapshot_date)                         AS recency_days,
    h.earlier_purchase_days,
    h.earlier_spending,
    h.earlier_purchase_days > 0                                                     AS has_earlier_history,
    h.purchase_days_12m + h.earlier_purchase_days                                   AS purchase_days_22m,
    h.previous_purchase_years,
    h.reactivated_in_rhythm_window,
    h.rhythm_purchase_days,
    h.rhythm_active_months,
    CASE WHEN h.rhythm_purchase_days >= ${rhythm_min_purchase_days} THEN h.rhythm_median_gap END
                                                                                    AS personal_median_gap,
    CASE WHEN h.rhythm_purchase_days >= ${rhythm_sensitivity_min_purchase_days} THEN h.rhythm_median_gap END
                                                                                    AS personal_median_gap_min4,
    r.median_gap                                                                    AS category_median_gap,
    r.p75_gap                                                                       AS category_p75_gap,
    r.rhythm_basis                                                                  AS category_rhythm_basis,
    r.department,
    c.recency_days                                                                  AS account_recency_days
FROM history AS h
JOIN snap.eligible_categories AS e USING (snapshot_date, label_version, category)
JOIN snap.category_rhythm AS r USING (snapshot_date, label_version, category)
JOIN snap.customer_snapshot AS c USING (snapshot_date, customer_id);

-- ---------------------------------------------------------------------------
-- Outcome side (evaluated snapshots only)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE outcome.customer_outcome AS
SELECT
    s.snapshot_date,
    s.customer_id,
    MIN(d.order_date)                                                               AS first_return_date,
    COUNT(d.order_date) > 0                                                         AS returned_12m,
    COUNT(d.order_date) FILTER (WHERE d.order_date <= w.outcome_365_end) > 0        AS returned_365d,
    COUNT(d.order_date)                                                             AS purchase_days_next_12m,
    COALESCE(SUM(d.spending), 0)                                                    AS spending_next_12m
FROM snap.customer_snapshot AS s
JOIN snap.snapshot_windows AS w USING (snapshot_date)
LEFT JOIN core.fact_customer_day AS d
    ON d.customer_id = s.customer_id AND d.order_date > s.snapshot_date AND d.order_date <= w.outcome_end
WHERE NOT w.is_scoring_only
GROUP BY s.snapshot_date, s.customer_id;

CREATE OR REPLACE TABLE outcome.category_outcome AS
SELECT
    s.snapshot_date, s.label_version, s.customer_id, s.category,
    MIN(d.order_date)                                                               AS first_return_date,
    COUNT(d.order_date) > 0                                                         AS returned_12m,
    COUNT(d.order_date) FILTER (WHERE d.order_date <= w.outcome_365_end) > 0        AS returned_365d,
    COUNT(d.order_date) FILTER (WHERE MONTH(d.order_date) IN ${holiday_months}
                                AND YEAR(d.order_date) = YEAR(s.snapshot_date)) > 0 AS holiday_return
FROM snap.category_snapshot AS s
JOIN snap.snapshot_windows AS w USING (snapshot_date)
LEFT JOIN snapshot_category_days AS d
    ON d.label_version = s.label_version AND d.customer_id = s.customer_id AND d.category = s.category
   AND d.order_date > s.snapshot_date AND d.order_date <= w.outcome_end
WHERE NOT w.is_scoring_only
GROUP BY s.snapshot_date, s.label_version, s.customer_id, s.category;

-- Same-product returns (spec Section 11): for returning relationships, products
-- bought in the 12-month history window against products bought after the snapshot.
CREATE OR REPLACE TABLE outcome.category_product_return AS
WITH labelled AS (
    SELECT 'source' AS label_version, source_category AS category, customer_id, order_date, product_id
    FROM core.fact_purchases WHERE source_category IS NOT NULL
    UNION ALL
    SELECT 'analysis', category, customer_id, order_date, product_id
    FROM core.fact_purchases WHERE category IS NOT NULL
),
returners AS (
    SELECT o.snapshot_date, o.label_version, o.customer_id, o.category, o.first_return_date,
           w.history_start, w.outcome_end
    FROM outcome.category_outcome AS o JOIN snap.snapshot_windows AS w USING (snapshot_date)
    WHERE o.returned_12m
),
history_products AS (
    SELECT r.snapshot_date, r.label_version, r.customer_id, r.category,
           LIST(DISTINCT l.product_id) FILTER (WHERE l.product_id IS NOT NULL) AS products,
           BOOL_OR(l.product_id IS NULL)                                       AS has_missing_id
    FROM returners AS r
    JOIN labelled AS l ON l.label_version = r.label_version AND l.customer_id = r.customer_id AND l.category = r.category
                      AND l.order_date BETWEEN r.history_start AND r.snapshot_date
    GROUP BY 1, 2, 3, 4
),
outcome_products AS (
    SELECT r.snapshot_date, r.label_version, r.customer_id, r.category,
           BOOL_OR(l.product_id IS NULL)                                                  AS has_missing_id,
           LIST(DISTINCT l.product_id) FILTER (WHERE l.product_id IS NOT NULL)            AS products,
           LIST(DISTINCT l.product_id) FILTER (WHERE l.product_id IS NOT NULL AND l.order_date = r.first_return_date)
                                                                                          AS first_return_products
    FROM returners AS r
    JOIN labelled AS l ON l.label_version = r.label_version AND l.customer_id = r.customer_id AND l.category = r.category
                      AND l.order_date > r.snapshot_date AND l.order_date <= r.outcome_end
    GROUP BY 1, 2, 3, 4
)
SELECT
    h.snapshot_date, h.label_version, h.customer_id, h.category,
    NOT h.has_missing_id AND NOT o.has_missing_id                                             AS product_ids_complete,
    len(list_intersect(o.first_return_products, h.products)) > 0                              AS exact_product_first_return,
    len(list_intersect(o.products, h.products)) > 0                                           AS exact_product_any,
    CASE WHEN h.has_missing_id OR o.has_missing_id THEN 'identifiers unavailable'
         WHEN len(list_intersect(o.products, h.products)) = 0 THEN 'different products only'
         WHEN len(list_intersect(o.products, h.products)) = len(o.products) THEN 'identical products only'
         ELSE 'mixed' END                                                                     AS return_kind
FROM history_products AS h
JOIN outcome_products AS o USING (snapshot_date, label_version, customer_id, category);
