-- 16_retention.sql
-- Phase 5: customer and category retention and purchase cycles (spec Section 10).
--
-- Index event (category-adoption cohorts, the primary cohorts): a customer's
-- first observed purchase-day in a category. Nothing before 2018-01-01 is
-- visible, so 2018 is look-back only: adoptions count from adoption_start
-- (2019-01-01). A first observed purchase is not an acquisition.
-- Event: the next purchase-day in the same category. Repeat within k days: the
-- next purchase-day is at most k days after the index (exact days).
-- Censoring: every participant is observed to analysis_end (2022-10-31), so a
-- horizon is observable only if index + k <= analysis_end; otherwise the cell is
-- NULL, never zero.
--
-- Both label versions are kept: 'source' (labels as delivered, used for the
-- cross-checks) and 'analysis' (gift cards under one category, D-035; primary).
--
-- Parameters: data_start, analysis_end, last_month, adoption_start,
-- complete_follow_up_end, horizons (VALUES list), max_month_offset,
-- max_customer_offset, reactivation_min_gap_days.

-- ---------------------------------------------------------------------------
-- Customer-category purchase-days on both label versions (local only)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TEMP TABLE category_days AS
SELECT DISTINCT 'source' AS label_version, source_category AS category, customer_id, order_date
FROM core.fact_purchases
WHERE source_category IS NOT NULL
UNION ALL
SELECT 'analysis', category, customer_id, order_date
FROM core.fact_customer_category_day;

-- ---------------------------------------------------------------------------
-- Adoption table: one row per customer x category x label version (customer-level;
-- stays in the database, never exported)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE core.fact_category_adoption AS
WITH ordered AS (
    SELECT
        label_version, category, customer_id, order_date,
        ROW_NUMBER() OVER w                                          AS day_number,
        LEAD(order_date) OVER w                                      AS next_date,
        COUNT(*) OVER (PARTITION BY label_version, category, customer_id) AS purchase_days
    FROM category_days
    WINDOW w AS (PARTITION BY label_version, category, customer_id ORDER BY order_date)
)
SELECT
    label_version,
    category,
    customer_id,
    order_date                                                       AS first_date,
    next_date                                                        AS second_date,
    DATE_DIFF('day', order_date, next_date)                          AS gap_days,
    DATE_DIFF('day', order_date, DATE '${analysis_end}')             AS follow_up_days,
    order_date >= DATE '${adoption_start}'                           AS is_adoption,
    purchase_days
FROM ordered
WHERE day_number = 1;

-- ---------------------------------------------------------------------------
-- k-day repeat rates for category-adoption cohorts
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.category_repeat_rates AS
WITH horizons (horizon_days) AS (
    VALUES ${horizons}
),
adoptions AS (
    SELECT a.label_version, a.category, a.first_date, a.gap_days, a.follow_up_days,
           COALESCE(p.is_panel, FALSE) AS is_panel, t.category_type
    FROM core.fact_category_adoption AS a
    LEFT JOIN core.category_panel AS p ON p.label_version = a.label_version AND p.category = a.category
    LEFT JOIN core.dim_category AS t ON a.label_version = 'analysis' AND t.category = a.category
    WHERE a.is_adoption
),
complete AS (
    SELECT * FROM adoptions WHERE first_date <= DATE '${complete_follow_up_end}'
),
grouped AS (
    SELECT label_version, 'panel' AS scope, 'all panel categories' AS group_name,
           'adopted 2019-01 to 2021-10' AS cohort, first_date, gap_days, follow_up_days
    FROM complete WHERE is_panel
    UNION ALL
    SELECT label_version, 'panel by adoption year', 'all panel categories',
           CAST(YEAR(first_date) AS VARCHAR), first_date, gap_days, follow_up_days
    FROM adoptions WHERE is_panel
    UNION ALL
    SELECT label_version, 'category', category, 'adopted 2019-01 to 2021-10', first_date, gap_days, follow_up_days
    FROM complete WHERE is_panel
    UNION ALL
    SELECT label_version, 'category type', category_type, 'adopted 2019-01 to 2021-10', first_date, gap_days, follow_up_days
    FROM complete WHERE is_panel AND label_version = 'analysis'
    UNION ALL
    SELECT label_version, 'all named categories', 'all named categories', 'adopted 2019-01 to 2021-10',
           first_date, gap_days, follow_up_days
    FROM complete WHERE label_version = 'analysis'
)
SELECT
    g.label_version,
    g.scope,
    g.group_name,
    g.cohort,
    h.horizon_days,
    COUNT(*)                                                                                  AS adopters,
    COUNT(*) FILTER (WHERE g.follow_up_days >= h.horizon_days)                                AS adopters_observable,
    COUNT(*) FILTER (WHERE g.follow_up_days >= h.horizon_days AND g.gap_days <= h.horizon_days) AS repeaters,
    CASE WHEN COUNT(*) FILTER (WHERE g.follow_up_days >= h.horizon_days) > 0 THEN
        COUNT(*) FILTER (WHERE g.follow_up_days >= h.horizon_days AND g.gap_days <= h.horizon_days)
        / COUNT(*) FILTER (WHERE g.follow_up_days >= h.horizon_days)
    END                                                                                       AS repeat_rate
FROM grouped AS g
CROSS JOIN horizons AS h
GROUP BY g.label_version, g.scope, g.group_name, g.cohort, h.horizon_days
ORDER BY g.label_version, g.scope, g.group_name, g.cohort, h.horizon_days;

-- ---------------------------------------------------------------------------
-- Exact-period monthly retention and cumulative repeat purchasing for
-- category-adoption cohorts (analysis labels, panel categories)
-- Month m = the calendar month m months after the adoption month.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.category_cohort_retention AS
WITH members AS (
    SELECT
        a.customer_id, a.category,
        CASE WHEN k.copy = 1 THEN 'all panel categories' ELSE 'type: ' || c.category_type END     AS group_name,
        YEAR(a.first_date)                                                                 AS cohort_year,
        CAST(DATE_TRUNC('month', a.first_date) AS DATE)                                    AS adoption_month,
        DATE_DIFF('month', DATE_TRUNC('month', a.first_date), DATE '${last_month}')         AS max_offset,
        DATE_DIFF('month', DATE_TRUNC('month', a.first_date), DATE_TRUNC('month', a.second_date)) AS second_offset
    FROM core.fact_category_adoption AS a
    JOIN core.category_panel AS p ON p.label_version = 'analysis' AND p.category = a.category AND p.is_panel
    JOIN core.dim_category AS c ON c.category = a.category
    CROSS JOIN (VALUES (1), (2)) AS k(copy)   -- each member counts in the panel total and in its type
    WHERE a.label_version = 'analysis' AND a.is_adoption
),
offsets AS (
    SELECT range AS month_offset FROM range(1, ${max_month_offset} + 1)
),
grid AS (
    SELECT DISTINCT m.group_name, m.cohort_year, o.month_offset
    FROM members AS m CROSS JOIN offsets AS o
),
observable AS (
    SELECT m.group_name, m.cohort_year, o.month_offset,
           COUNT(*)                                                         AS observable_members,
           COUNT(*) FILTER (WHERE m.second_offset <= o.month_offset)        AS repeated_by_month
    FROM members AS m
    JOIN offsets AS o ON o.month_offset <= m.max_offset
    GROUP BY 1, 2, 3
),
active AS (
    SELECT m.group_name, m.cohort_year,
           DATE_DIFF('month', m.adoption_month, DATE_TRUNC('month', d.order_date)) AS month_offset,
           COUNT(DISTINCT (m.customer_id, m.category))                             AS active_members
    FROM members AS m
    JOIN core.fact_customer_category_day AS d
        ON d.customer_id = m.customer_id AND d.category = m.category
       AND DATE_TRUNC('month', d.order_date) > m.adoption_month
    GROUP BY 1, 2, 3
),
sizes AS (
    SELECT group_name, cohort_year, COUNT(*) AS cohort_size FROM members GROUP BY 1, 2
)
SELECT
    g.group_name,
    g.cohort_year,
    s.cohort_size,
    g.month_offset,
    COALESCE(o.observable_members, 0)                                         AS observable_members,
    CASE WHEN o.observable_members > 0 THEN COALESCE(a.active_members, 0) END AS active_members,
    CASE WHEN o.observable_members > 0 THEN COALESCE(a.active_members, 0) / o.observable_members END AS retention_rate,
    CASE WHEN o.observable_members > 0 THEN o.repeated_by_month / o.observable_members END           AS cumulative_repeat_rate
FROM grid AS g
JOIN sizes AS s USING (group_name, cohort_year)
LEFT JOIN observable AS o USING (group_name, cohort_year, month_offset)
LEFT JOIN active AS a USING (group_name, cohort_year, month_offset)
ORDER BY g.group_name, g.cohort_year, g.month_offset;

-- ---------------------------------------------------------------------------
-- Annual first-observed customer cohorts (supplementary). The 2018 cohort is
-- left-censored: its members may have bought before 2018.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.customer_cohort_retention AS
WITH members AS (
    SELECT customer_id, first_observed_year AS cohort_year,
           CAST(DATE_TRUNC('month', first_purchase_date) AS DATE)                           AS first_month,
           DATE_DIFF('month', DATE_TRUNC('month', first_purchase_date), DATE '${last_month}') AS max_offset
    FROM core.dim_customer
    WHERE has_valid_purchase
),
offsets AS (
    SELECT range AS month_offset FROM range(1, ${max_customer_offset} + 1)
),
observable AS (
    SELECT m.cohort_year, o.month_offset, COUNT(*) AS observable_members
    FROM members AS m JOIN offsets AS o ON o.month_offset <= m.max_offset
    GROUP BY 1, 2
),
active AS (
    SELECT m.cohort_year, DATE_DIFF('month', m.first_month, f.month_start) AS month_offset, COUNT(*) AS active_members
    FROM members AS m
    JOIN core.fact_customer_month AS f ON f.customer_id = m.customer_id AND f.is_active AND f.month_start > m.first_month
    GROUP BY 1, 2
),
grid AS (
    SELECT DISTINCT m.cohort_year, o.month_offset FROM members AS m CROSS JOIN offsets AS o
)
SELECT
    g.cohort_year,
    g.cohort_year = YEAR(DATE '${data_start}')                                    AS is_left_censored,
    (SELECT COUNT(*) FROM members AS x WHERE x.cohort_year = g.cohort_year)       AS cohort_size,
    g.month_offset,
    COALESCE(o.observable_members, 0)                                             AS observable_members,
    CASE WHEN o.observable_members > 0 THEN COALESCE(a.active_members, 0) END     AS active_members,
    CASE WHEN o.observable_members > 0 THEN COALESCE(a.active_members, 0) / o.observable_members END AS retention_rate
FROM grid AS g
LEFT JOIN observable AS o USING (cohort_year, month_offset)
LEFT JOIN active AS a USING (cohort_year, month_offset)
ORDER BY g.cohort_year, g.month_offset;

CREATE OR REPLACE TABLE mart.customer_repeat_rates AS
WITH horizons (horizon_days) AS (
    VALUES ${horizons}
),
firsts AS (
    SELECT customer_id, first_observed_year AS cohort_year, first_purchase_date AS first_date,
           DATE_DIFF('day', first_purchase_date, DATE '${analysis_end}') AS follow_up_days
    FROM core.dim_customer WHERE has_valid_purchase
),
seconds AS (
    SELECT f.customer_id, MIN(d.order_date) AS second_date
    FROM firsts AS f JOIN core.fact_customer_day AS d ON d.customer_id = f.customer_id AND d.order_date > f.first_date
    GROUP BY f.customer_id
)
SELECT
    f.cohort_year,
    f.cohort_year = YEAR(DATE '${data_start}')                                                    AS is_left_censored,
    h.horizon_days,
    COUNT(*)                                                                                       AS cohort_size,
    COUNT(*) FILTER (WHERE f.follow_up_days >= h.horizon_days)                                     AS observable,
    COUNT(*) FILTER (WHERE f.follow_up_days >= h.horizon_days
                     AND DATE_DIFF('day', f.first_date, s.second_date) <= h.horizon_days)          AS repeaters,
    CASE WHEN COUNT(*) FILTER (WHERE f.follow_up_days >= h.horizon_days) > 0 THEN
        COUNT(*) FILTER (WHERE f.follow_up_days >= h.horizon_days
                         AND DATE_DIFF('day', f.first_date, s.second_date) <= h.horizon_days)
        / COUNT(*) FILTER (WHERE f.follow_up_days >= h.horizon_days)
    END                                                                                            AS repeat_rate
FROM firsts AS f
LEFT JOIN seconds AS s USING (customer_id)
CROSS JOIN horizons AS h
GROUP BY f.cohort_year, h.horizon_days
ORDER BY f.cohort_year, h.horizon_days;

-- ---------------------------------------------------------------------------
-- Purchase cycles: gaps between consecutive purchase-days, whole window.
-- Interval-weighted: every gap counts once. Customer-weighted: each repeat
-- shopper's median (or mean) gap counts once.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.purchase_cycles AS
WITH category_gaps AS (
    SELECT label_version, category, customer_id,
           DATE_DIFF('day', LAG(order_date) OVER (PARTITION BY label_version, category, customer_id ORDER BY order_date),
                     order_date) AS gap_days
    FROM category_days
),
account_gaps AS (
    SELECT 'analysis' AS label_version, 'all purchases' AS category, customer_id,
           DATE_DIFF('day', LAG(order_date) OVER (PARTITION BY customer_id ORDER BY order_date), order_date) AS gap_days
    FROM core.fact_customer_day
),
typed_gaps AS (
    SELECT g.label_version, 'type: ' || c.category_type AS category, g.customer_id || '|' || g.category AS customer_id,
           g.gap_days
    FROM category_gaps AS g
    JOIN core.dim_category AS c ON c.category = g.category
    JOIN core.category_panel AS p ON p.label_version = 'analysis' AND p.category = g.category AND p.is_panel
    WHERE g.label_version = 'analysis'
),
all_gaps AS (
    SELECT 'category' AS scope, * FROM category_gaps WHERE gap_days IS NOT NULL
    UNION ALL
    SELECT 'account', * FROM account_gaps WHERE gap_days IS NOT NULL
    UNION ALL
    SELECT 'category type (panel)', * FROM typed_gaps WHERE gap_days IS NOT NULL
),
per_customer AS (
    SELECT scope, label_version, category, customer_id, MEDIAN(gap_days) AS median_gap, AVG(gap_days) AS mean_gap
    FROM all_gaps GROUP BY 1, 2, 3, 4
),
interval_stats AS (
    SELECT scope, label_version, category,
           COUNT(*)                          AS gaps,
           QUANTILE_CONT(gap_days, 0.25)     AS interval_p25,
           MEDIAN(gap_days)                  AS interval_median,
           QUANTILE_CONT(gap_days, 0.75)     AS interval_p75,
           AVG(gap_days)                     AS interval_mean
    FROM all_gaps GROUP BY 1, 2, 3
),
customer_stats AS (
    SELECT scope, label_version, category,
           COUNT(*)                          AS repeat_customers,
           MEDIAN(median_gap)                AS customer_weighted_median,
           AVG(mean_gap)                     AS customer_weighted_mean
    FROM per_customer GROUP BY 1, 2, 3
)
SELECT i.scope, i.label_version, i.category, c.repeat_customers, i.gaps,
       i.interval_p25, i.interval_median, i.interval_p75, i.interval_mean,
       c.customer_weighted_median, c.customer_weighted_mean
FROM interval_stats AS i
JOIN customer_stats AS c USING (scope, label_version, category)
ORDER BY i.scope, i.label_version, i.category;

-- ---------------------------------------------------------------------------
-- Reactivation: purchase-days classified by the gap since the previous one.
-- 'first observed' purchase-days in 2018 are left-censored (no look-back).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.reactivation AS
WITH account_days AS (
    SELECT 'account (any purchase)' AS level, customer_id, order_date,
           LAG(order_date) OVER (PARTITION BY customer_id ORDER BY order_date) AS previous_date
    FROM core.fact_customer_day
),
relationship_days AS (
    SELECT 'customer x panel category (analysis labels)', d.customer_id, d.order_date,
           LAG(d.order_date) OVER (PARTITION BY d.customer_id, d.category ORDER BY d.order_date)
    FROM core.fact_customer_category_day AS d
    JOIN core.category_panel AS p ON p.label_version = 'analysis' AND p.category = d.category AND p.is_panel
),
classified AS (
    SELECT level, customer_id, YEAR(order_date) AS year,
           CASE WHEN previous_date IS NULL THEN 'first observed'
                WHEN DATE_DIFF('day', previous_date, order_date) >= ${reactivation_min_gap_days} THEN 'reactivation'
                ELSE 'repeat' END AS purchase_kind
    FROM (SELECT * FROM account_days UNION ALL SELECT * FROM relationship_days)
)
SELECT
    level,
    year,
    year = YEAR(DATE '${data_start}')                                                  AS is_left_censored,
    purchase_kind,
    COUNT(*)                                                                           AS purchase_days,
    COUNT(DISTINCT customer_id)                                                        AS accounts,
    COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY level, year)                           AS share_of_purchase_days
FROM classified
GROUP BY level, year, purchase_kind
ORDER BY level, year, purchase_kind;

-- ---------------------------------------------------------------------------
-- Department retention: first observed purchase-day in a department (any of
-- its categories, analysis labels) and the next one in the same department.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.department_repeat_rates AS
WITH horizons (horizon_days) AS (
    VALUES ${horizons}
),
department_days AS (
    SELECT DISTINCT d.customer_id, c.department, d.order_date
    FROM core.fact_customer_category_day AS d JOIN core.dim_category AS c USING (category)
),
ordered AS (
    SELECT customer_id, department, order_date,
           ROW_NUMBER() OVER w AS day_number, LEAD(order_date) OVER w AS next_date
    FROM department_days
    WINDOW w AS (PARTITION BY customer_id, department ORDER BY order_date)
),
adoptions AS (
    SELECT department, DATE_DIFF('day', order_date, next_date) AS gap_days
    FROM ordered
    WHERE day_number = 1
      AND order_date BETWEEN DATE '${adoption_start}' AND DATE '${complete_follow_up_end}'
)
SELECT
    a.department,
    h.horizon_days,
    COUNT(*)                                                     AS adopters,
    COUNT(*) FILTER (WHERE a.gap_days <= h.horizon_days)         AS repeaters,
    COUNT(*) FILTER (WHERE a.gap_days <= h.horizon_days) / COUNT(*) AS repeat_rate
FROM adoptions AS a
CROSS JOIN horizons AS h
GROUP BY a.department, h.horizon_days
ORDER BY a.department, h.horizon_days;

-- Department breadth: how many categories each department holds and the average
-- category-level repeat rate of its categories (categories with enough adoptions),
-- to set beside the department-level rates above.
CREATE OR REPLACE TABLE mart.department_category_repeat AS
WITH category_rates AS (
    SELECT
        a.category,
        COUNT(*)                                                  AS adoptions,
        COUNT(*) FILTER (WHERE a.gap_days <= 90) / COUNT(*)       AS repeat_90,
        COUNT(*) FILTER (WHERE a.gap_days <= 365) / COUNT(*)      AS repeat_365
    FROM core.fact_category_adoption AS a
    WHERE a.label_version = 'analysis' AND a.is_adoption
      AND a.first_date <= DATE '${complete_follow_up_end}'
    GROUP BY a.category
)
SELECT
    c.department,
    COUNT(*)                                                                         AS categories,
    COUNT(*) FILTER (WHERE r.adoptions >= ${min_accounts_per_group})                 AS categories_with_enough_adoptions,
    AVG(r.repeat_90) FILTER (WHERE r.adoptions >= ${min_accounts_per_group})         AS mean_category_repeat_90,
    AVG(r.repeat_365) FILTER (WHERE r.adoptions >= ${min_accounts_per_group})        AS mean_category_repeat_365
FROM core.dim_category AS c
LEFT JOIN category_rates AS r USING (category)
GROUP BY c.department
ORDER BY c.department;
