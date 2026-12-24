-- 20_seasonality.sql
-- Phase 7: seasonality (spec Section 15). Purchase-day grain throughout; rates are
-- per calendar day, so months and seasons of different length compare fairly.
--
--   raw holiday index         Nov-Dec customer-category purchase-days per day /
--                             Jan-Oct purchase-days per day, index years pooled
--   panel holiday index       the same ratio pooled over panel categories
--   panel-adjusted index      raw / panel (below 1: the category's share falls in the holidays)
--   year-normalized index     the mean of each index year's own raw index
--   holiday concentration     share of the category's purchase-days falling in Nov-Dec
-- Promotion sensitivity drops verified Prime Day dates from Jan-Oct and/or Black Friday
-- to Cyber Monday from Nov-Dec (both purchase-days and day counts).
-- Holiday cohorts: each shopper's first November-December purchase-day in a category
-- during the cohort seasons; returns in Jan-Feb, Jan-Oct and Nov-Dec of the next year,
-- and in Nov-Dec of the next year with no purchase in its Jan-Oct (seasonal reactivation).
-- Both label versions ('source' = original labels, 'analysis' = merged gift-card labels).
--
-- Parameters: index_years, cohort_years, holiday_months (SQL lists), recency_bucket_days,
-- signature_categories (SQL list).

CREATE OR REPLACE TEMP TABLE seasonal_days AS
SELECT DISTINCT 'source' AS label_version, source_category AS category, customer_id, order_date
FROM core.fact_purchases WHERE source_category IS NOT NULL
UNION ALL
SELECT 'analysis', category, customer_id, order_date FROM core.fact_customer_category_day;

CREATE OR REPLACE TEMP TABLE day_flags AS
SELECT
    d.date,
    d.year,
    MONTH(d.date) IN ${holiday_months}                                                         AS is_holiday,
    EXISTS (SELECT 1 FROM core.retail_calendar AS r
            WHERE r.date = d.date AND r.event IN ('prime_day', 'prime_early_access_sale'))     AS is_prime,
    EXISTS (SELECT 1 FROM core.retail_calendar AS r
            WHERE r.date = d.date AND r.event = 'black_friday_to_cyber_monday')                AS is_cyber_weekend
FROM core.dim_date AS d;

-- ---------------------------------------------------------------------------
-- Holiday indices by variant
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.holiday_index_variants AS
WITH variants (variant_order, variant, drop_prime, drop_cyber) AS (
    VALUES (1, 'baseline', FALSE, FALSE),
           (2, 'excluding Prime Day dates from January-October', TRUE, FALSE),
           (3, 'excluding Black Friday to Cyber Monday from November-December', FALSE, TRUE),
           (4, 'excluding both', TRUE, TRUE)
),
kept_days AS (
    SELECT v.variant_order, v.variant, f.*
    FROM variants AS v CROSS JOIN day_flags AS f
    WHERE f.year IN ${index_years}
      AND NOT (v.drop_prime AND NOT f.is_holiday AND f.is_prime)
      AND NOT (v.drop_cyber AND f.is_holiday AND f.is_cyber_weekend)
),
calendar AS (
    SELECT variant_order, variant, COUNT(*) FILTER (WHERE is_holiday) AS holiday_days,
           COUNT(*) FILTER (WHERE NOT is_holiday) AS other_days
    FROM kept_days GROUP BY 1, 2
),
counts AS (
    SELECT k.variant_order, s.label_version, s.category,
           COUNT(*) FILTER (WHERE k.is_holiday)     AS holiday_purchase_days,
           COUNT(*) FILTER (WHERE NOT k.is_holiday) AS other_purchase_days
    FROM seasonal_days AS s JOIN kept_days AS k ON k.date = s.order_date
    GROUP BY 1, 2, 3
)
SELECT c.variant_order, c.variant, n.label_version, n.category, n.holiday_purchase_days, n.other_purchase_days,
       c.holiday_days, c.other_days,
       (n.holiday_purchase_days / c.holiday_days) / NULLIF(n.other_purchase_days / c.other_days, 0) AS raw_index,
       COALESCE(p.is_panel, FALSE) AS is_panel
FROM counts AS n
JOIN calendar AS c USING (variant_order)
LEFT JOIN core.category_panel AS p ON p.label_version = n.label_version AND p.category = n.category;

CREATE OR REPLACE TABLE mart.holiday_summary AS
WITH panel AS (
    SELECT variant_order, variant, label_version,
           (SUM(holiday_purchase_days) / MAX(holiday_days)) / (SUM(other_purchase_days) / MAX(other_days)) AS panel_index,
           COUNT(*) AS panel_categories
    FROM mart.holiday_index_variants WHERE is_panel GROUP BY 1, 2, 3
)
SELECT
    p.variant_order, p.variant, p.label_version, p.panel_index, p.panel_categories,
    COUNT(*) FILTER (WHERE v.is_panel AND v.raw_index >= ${index_threshold})                    AS panel_categories_raw_at_threshold,
    COUNT(*) FILTER (WHERE v.is_panel AND v.raw_index / p.panel_index >= ${index_threshold})    AS panel_categories_adjusted_at_threshold,
    MAX(v.raw_index / p.panel_index) FILTER (WHERE v.category = 'CALENDAR')                     AS calendar_adjusted_index
FROM panel AS p
JOIN mart.holiday_index_variants AS v USING (variant_order, label_version)
GROUP BY p.variant_order, p.variant, p.label_version, p.panel_index, p.panel_categories;

-- Baseline indices with the panel adjustment, by-year indices, the year-normalized
-- index and holiday concentration.
CREATE OR REPLACE TABLE mart.holiday_index_by_year AS
WITH calendar AS (
    SELECT year, COUNT(*) FILTER (WHERE is_holiday) AS holiday_days, COUNT(*) FILTER (WHERE NOT is_holiday) AS other_days
    FROM day_flags WHERE year IN ${index_years} GROUP BY 1
)
SELECT s.label_version, s.category, YEAR(s.order_date) AS year,
       COUNT(*) FILTER (WHERE MONTH(s.order_date) IN ${holiday_months})     AS holiday_purchase_days,
       COUNT(*) FILTER (WHERE MONTH(s.order_date) NOT IN ${holiday_months}) AS other_purchase_days,
       (COUNT(*) FILTER (WHERE MONTH(s.order_date) IN ${holiday_months}) / MAX(c.holiday_days))
       / NULLIF(COUNT(*) FILTER (WHERE MONTH(s.order_date) NOT IN ${holiday_months}) / MAX(c.other_days), 0) AS raw_index
FROM seasonal_days AS s JOIN calendar AS c ON c.year = YEAR(s.order_date)
GROUP BY 1, 2, 3;

CREATE OR REPLACE TABLE mart.holiday_indices AS
SELECT
    v.label_version, v.category, v.is_panel,
    v.holiday_purchase_days, v.other_purchase_days,
    v.holiday_purchase_days / (v.holiday_purchase_days + v.other_purchase_days)   AS holiday_concentration,
    v.raw_index,
    s.panel_index,
    v.raw_index / s.panel_index                                                    AS panel_adjusted_index,
    y.year_normalized_index,
    y.years_with_index
FROM mart.holiday_index_variants AS v
JOIN mart.holiday_summary AS s USING (variant_order, label_version)
LEFT JOIN (
    SELECT label_version, category, AVG(raw_index) AS year_normalized_index, COUNT(raw_index) AS years_with_index
    FROM mart.holiday_index_by_year GROUP BY 1, 2
) AS y USING (label_version, category)
WHERE v.variant_order = 1;

-- ---------------------------------------------------------------------------
-- Monthly indices (labels not used for accounts; panel on merged labels)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.monthly_seasonality AS
WITH accounts AS (
    SELECT CAST(DATE_TRUNC('month', order_date) AS DATE) AS month_start, COUNT(*) AS purchase_days
    FROM core.fact_customer_day GROUP BY 1
),
panel AS (
    SELECT CAST(DATE_TRUNC('month', s.order_date) AS DATE) AS month_start, COUNT(*) AS purchase_days
    FROM seasonal_days AS s
    JOIN core.category_panel AS p ON p.label_version = s.label_version AND p.category = s.category AND p.is_panel
    WHERE s.label_version = 'analysis' GROUP BY 1
),
days AS (
    SELECT month_start, year, MONTH(month_start) AS month, COUNT(*) AS days FROM core.dim_date GROUP BY 1, 2, 3
),
years AS (
    SELECT d.year,
           SUM(COALESCE(a.purchase_days, 0)) / SUM(d.days) AS account_rate,
           SUM(COALESCE(p.purchase_days, 0)) / SUM(d.days) AS panel_rate
    FROM days AS d LEFT JOIN accounts AS a USING (month_start) LEFT JOIN panel AS p USING (month_start)
    WHERE d.year IN ${index_years} GROUP BY 1
)
SELECT
    d.month_start, d.year, d.month, d.days,
    COALESCE(a.purchase_days, 0)                                      AS account_purchase_days,
    COALESCE(a.purchase_days, 0) / d.days                             AS account_purchase_days_per_day,
    (COALESCE(a.purchase_days, 0) / d.days) / NULLIF(y.account_rate, 0) AS account_monthly_index,
    COALESCE(p.purchase_days, 0)                                      AS panel_purchase_days,
    COALESCE(p.purchase_days, 0) / d.days                             AS panel_purchase_days_per_day,
    (COALESCE(p.purchase_days, 0) / d.days) / NULLIF(y.panel_rate, 0) AS panel_monthly_index,
    (SELECT STRING_AGG(DISTINCT r.event, ', ' ORDER BY r.event) FROM core.retail_calendar AS r
      WHERE DATE_TRUNC('month', r.date) = d.month_start)  AS retail_events
FROM days AS d
LEFT JOIN accounts AS a USING (month_start)
LEFT JOIN panel AS p USING (month_start)
LEFT JOIN years AS y USING (year)
ORDER BY d.month_start;

CREATE OR REPLACE TABLE mart.month_of_year_index AS
SELECT month,
       AVG(account_monthly_index) AS account_index,
       AVG(panel_monthly_index)   AS panel_index,
       COUNT(account_monthly_index) AS years
FROM mart.monthly_seasonality
WHERE year IN ${index_years}
GROUP BY month
ORDER BY month;

-- ---------------------------------------------------------------------------
-- Holiday cohorts (same-season retention and seasonal reactivation)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.holiday_cohorts AS
WITH firsts AS (
    SELECT label_version, category, customer_id, MIN(order_date) AS first_holiday_date
    FROM seasonal_days
    WHERE MONTH(order_date) IN ${holiday_months} AND YEAR(order_date) IN ${cohort_years}
    GROUP BY 1, 2, 3
),
followed AS (
    SELECT
        f.label_version, f.category, f.customer_id, YEAR(f.first_holiday_date) AS cohort_year,
        BOOL_OR(s.order_date BETWEEN MAKE_DATE(YEAR(f.first_holiday_date) + 1, 1, 1)
                                 AND LAST_DAY(MAKE_DATE(YEAR(f.first_holiday_date) + 1, 2, 1)))    AS returned_jan_feb,
        BOOL_OR(s.order_date BETWEEN MAKE_DATE(YEAR(f.first_holiday_date) + 1, 1, 1)
                                 AND MAKE_DATE(YEAR(f.first_holiday_date) + 1, 10, 31))           AS returned_jan_oct,
        BOOL_OR(s.order_date BETWEEN MAKE_DATE(YEAR(f.first_holiday_date) + 1, 11, 1)
                                 AND MAKE_DATE(YEAR(f.first_holiday_date) + 1, 12, 31))           AS returned_next_holiday
    FROM firsts AS f
    LEFT JOIN seasonal_days AS s
        ON s.label_version = f.label_version AND s.category = f.category AND s.customer_id = f.customer_id
       AND s.order_date > f.first_holiday_date
    GROUP BY 1, 2, 3, 4
),
cohorts AS (
    SELECT *, CAST(cohort_year AS VARCHAR) AS cohort FROM followed
    UNION ALL
    SELECT *, 'pooled' FROM followed
)
SELECT
    label_version, category, cohort,
    COUNT(*)                                                                             AS eligible,
    COUNT(*) FILTER (WHERE returned_jan_feb)                                             AS returned_jan_feb,
    COUNT(*) FILTER (WHERE returned_jan_oct)                                             AS returned_jan_oct,
    COUNT(*) FILTER (WHERE returned_next_holiday)                                        AS returned_next_holiday,
    COUNT(*) FILTER (WHERE returned_next_holiday AND NOT COALESCE(returned_jan_oct, FALSE)) AS returned_next_holiday_skipping_jan_oct
FROM cohorts
GROUP BY 1, 2, 3;

-- ---------------------------------------------------------------------------
-- Signature chart: return probability by days since the last purchase and
-- category type (October snapshots, merged gift-card labels, frozen typology)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.return_probability_by_recency AS
WITH base AS (
    SELECT s.snapshot_date, c.category_type,
           LEAST(FLOOR(s.recency_days / ${recency_bucket_days}) * ${recency_bucket_days}, 360) AS recency_bucket_start,
           o.returned_12m, o.holiday_return
    FROM snap.category_snapshot AS s
    JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
    JOIN core.dim_category AS c USING (category)
    JOIN snap.snapshot_windows AS w USING (snapshot_date)
    WHERE s.label_version = 'analysis' AND w.snapshot_kind = 'primary'
)
SELECT CAST(snapshot_date AS VARCHAR) AS snapshot, category_type, recency_bucket_start,
       COUNT(*) AS relationships, AVG(returned_12m::INT) AS return_rate, AVG(holiday_return::INT) AS holiday_return_rate
FROM base GROUP BY 1, 2, 3
UNION ALL
SELECT 'pooled', category_type, recency_bucket_start, COUNT(*), AVG(returned_12m::INT), AVG(holiday_return::INT)
FROM base GROUP BY 2, 3
ORDER BY 1, 2, 3;

-- Single-category curves (30-day bands; the report merges adjacent bands until each
-- holds at least the publication minimum of relationships).
CREATE OR REPLACE TABLE mart.return_probability_selected AS
SELECT s.category,
       LEAST(FLOOR(s.recency_days / ${recency_bucket_days}) * ${recency_bucket_days}, 360) AS recency_bucket_start,
       COUNT(*)                                       AS relationships,
       COUNT(*) FILTER (WHERE o.returned_12m)         AS returned,
       COUNT(*) FILTER (WHERE o.holiday_return)       AS holiday_returned
FROM snap.category_snapshot AS s
JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
JOIN snap.snapshot_windows AS w USING (snapshot_date)
WHERE s.label_version = 'analysis' AND w.snapshot_kind = 'primary' AND s.category IN ${signature_categories}
GROUP BY 1, 2
ORDER BY 1, 2;
