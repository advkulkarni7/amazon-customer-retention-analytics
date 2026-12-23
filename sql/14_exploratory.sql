-- 14_exploratory.sql
-- Phase 4: CPI adjustment, monthly and period trends, category coverage,
-- department contribution and descriptive pandemic-era comparisons (spec
-- Section 9). Aggregates only. Category analyses use the analysis labels
-- (gift cards under one category, D-035) unless a label version is stated.
--
-- Real dollars: monthly spending x CPI(base month) / CPI(month), CPI-U all items
-- not seasonally adjusted (FRED CPIAUCNS), constant October 2022 dollars. General
-- CPI does not measure changes in the prices of the products bought on Amazon.
--
-- Parameters: base_month, analysis_start, analysis_end, comparison_last_month,
-- pandemic_periods (VALUES list: label, start, end).

-- ---------------------------------------------------------------------------
-- CPI by month and the factor to constant base-month dollars
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE core.cpi_monthly AS
WITH cpi AS (
    SELECT CAST(observation_date AS DATE) AS month_start,
           TRY_CAST(NULLIF(TRIM(CPIAUCNS), '') AS DECIMAL(10, 3)) AS cpi
    FROM raw.fred_cpi
)
SELECT
    m.month_start,
    c.cpi,
    (SELECT cpi FROM cpi WHERE month_start = DATE '${base_month}') / c.cpi   AS real_factor
FROM (SELECT DISTINCT month_start FROM core.dim_date) AS m
LEFT JOIN cpi AS c USING (month_start)
ORDER BY m.month_start;

-- ---------------------------------------------------------------------------
-- Monthly trends
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.monthly_trends AS
WITH monthly AS (
    SELECT
        month_start,
        COUNT(*) FILTER (WHERE is_active)          AS active_accounts,
        SUM(purchase_days)                         AS purchase_days,
        SUM(records)                               AS records,
        SUM(units)                                 AS units,
        SUM(spending)                              AS spending_nominal,
        SUM(named_categories)                      AS account_categories   -- sum over accounts of distinct categories
    FROM core.fact_customer_month
    GROUP BY month_start
),
extras AS (
    SELECT
        CAST(DATE_TRUNC('month', order_date) AS DATE)                          AS month_start,
        COALESCE(SUM(purchase_value) FILTER (WHERE is_gift_card_candidate), 0) AS gift_card_spending,
        COALESCE(SUM(purchase_value) FILTER (WHERE category IS NULL), 0)       AS uncategorized_spending
    FROM core.fact_purchases
    GROUP BY 1
)
SELECT
    m.month_start,
    m.active_accounts,
    m.purchase_days,
    m.records,
    m.units,
    m.spending_nominal,
    CAST(m.spending_nominal * c.real_factor AS DECIMAL(18, 2))   AS spending_real,
    c.real_factor,
    m.spending_nominal / m.active_accounts                       AS spending_per_active_account,
    m.spending_nominal / m.purchase_days                         AS spend_per_purchase_day,
    m.purchase_days / m.active_accounts                          AS purchase_days_per_account,
    m.units / m.purchase_days                                    AS units_per_purchase_day,
    m.spending_nominal / m.units                                 AS average_price_per_unit,
    m.account_categories / m.active_accounts                     AS category_diversity,
    e.gift_card_spending,
    e.uncategorized_spending
FROM monthly AS m
JOIN core.cpi_monthly AS c USING (month_start)
LEFT JOIN extras AS e USING (month_start)
ORDER BY m.month_start;

-- ---------------------------------------------------------------------------
-- Period trends: calendar years and comparable January-October periods
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.period_trends AS
WITH periods AS (
    SELECT 'calendar year' AS period_type, year,
           MAKE_DATE(year, 1, 1) AS period_start,
           LEAST(MAKE_DATE(year, 12, 31), DATE '${analysis_end}') AS period_end
    FROM (SELECT DISTINCT year FROM core.dim_date)
    UNION ALL
    SELECT 'January-October', year,
           MAKE_DATE(year, 1, 1),
           LAST_DAY(MAKE_DATE(year, ${comparison_last_month}, 1))
    FROM (SELECT DISTINCT year FROM core.dim_date)
),
real_purchases AS (
    SELECT f.*, f.purchase_value * c.real_factor AS real_value
    FROM core.fact_purchases AS f
    JOIN core.cpi_monthly AS c ON c.month_start = DATE_TRUNC('month', f.order_date)
),
measured AS (
    SELECT
        p.period_type,
        p.year,
        p.period_start,
        p.period_end,
        COUNT(DISTINCT r.customer_id)                     AS active_accounts,
        COUNT(DISTINCT (r.customer_id, r.order_date))     AS purchase_days,
        COUNT(*)                                          AS records,
        SUM(r.quantity)                                   AS units,
        SUM(r.purchase_value)                             AS spending_nominal,
        SUM(r.real_value)                                 AS spending_real,
        COUNT(DISTINCT (r.customer_id, r.category)) FILTER (WHERE r.category IS NOT NULL) AS account_categories,
        COALESCE(SUM(r.purchase_value) FILTER (WHERE r.is_gift_card_candidate), 0)       AS gift_card_spending
    FROM periods AS p
    JOIN real_purchases AS r ON r.order_date BETWEEN p.period_start AND p.period_end
    GROUP BY p.period_type, p.year, p.period_start, p.period_end
)
SELECT
    *,
    period_end = LAST_DAY(MAKE_DATE(year, 12, 1)) OR period_type = 'January-October'  AS is_complete_period,
    CAST(spending_nominal AS DOUBLE) / active_accounts      AS spending_per_active_account,
    CAST(spending_nominal AS DOUBLE) / purchase_days        AS spend_per_purchase_day,
    purchase_days / active_accounts                         AS purchase_days_per_account,
    units / purchase_days                                   AS units_per_purchase_day,
    CAST(spending_nominal AS DOUBLE) / units                AS average_price_per_unit,
    account_categories / active_accounts                    AS category_diversity,
    spending_real / spending_nominal                        AS average_real_factor,
    -- Changes compare like with like: an incomplete calendar year (2022) gets none.
    CASE WHEN period_type = 'January-October' OR period_end = LAST_DAY(MAKE_DATE(year, 12, 1)) THEN
        100 * (CAST(spending_nominal AS DOUBLE)
               / LAG(spending_nominal) OVER (PARTITION BY period_type ORDER BY year) - 1) END   AS nominal_change_pct,
    CASE WHEN period_type = 'January-October' OR period_end = LAST_DAY(MAKE_DATE(year, 12, 1)) THEN
        100 * (spending_real / LAG(spending_real) OVER (PARTITION BY period_type ORDER BY year) - 1) END AS real_change_pct
FROM measured
ORDER BY period_type, year;

-- ---------------------------------------------------------------------------
-- Category coverage: panel / other named / uncategorized, both label versions
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.category_coverage AS
WITH labelled AS (
    SELECT 'source' AS label_version, f.order_date, f.purchase_value,
           CASE WHEN f.source_category IS NULL THEN 'uncategorized'
                WHEN p.is_panel THEN 'panel' ELSE 'other named' END AS coverage_group
    FROM core.fact_purchases AS f
    LEFT JOIN core.category_panel AS p ON p.label_version = 'source' AND p.category = f.source_category
    UNION ALL
    SELECT 'analysis', f.order_date, f.purchase_value,
           CASE WHEN f.category IS NULL THEN 'uncategorized'
                WHEN p.is_panel THEN 'panel' ELSE 'other named' END
    FROM core.fact_purchases AS f
    LEFT JOIN core.category_panel AS p ON p.label_version = 'analysis' AND p.category = f.category
),
by_period AS (
    SELECT label_version, CAST(YEAR(order_date) AS VARCHAR) AS period, coverage_group,
           COUNT(*) AS records, SUM(purchase_value) AS spending
    FROM labelled GROUP BY ALL
    UNION ALL
    SELECT label_version, 'whole window', coverage_group, COUNT(*), SUM(purchase_value)
    FROM labelled GROUP BY ALL
)
SELECT
    *,
    records / SUM(records) OVER (PARTITION BY label_version, period)                              AS record_share,
    CAST(spending AS DOUBLE) / SUM(spending) OVER (PARTITION BY label_version, period)            AS spending_share
FROM by_period
ORDER BY label_version, period, coverage_group;

-- ---------------------------------------------------------------------------
-- Department and category contribution: January-October of each year
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.department_contribution AS
WITH jan_oct AS (
    SELECT YEAR(f.order_date) AS year, COALESCE(c.department, 'Uncategorized') AS department,
           SUM(f.purchase_value) AS spending, COUNT(DISTINCT f.customer_id) AS shoppers
    FROM core.fact_purchases AS f
    LEFT JOIN core.dim_category AS c USING (category)
    WHERE MONTH(f.order_date) <= ${comparison_last_month}
    GROUP BY ALL
)
SELECT
    year,
    department,
    spending,
    shoppers,
    CAST(spending AS DOUBLE) / SUM(spending) OVER (PARTITION BY year)                  AS spending_share,
    spending - LAG(spending) OVER (PARTITION BY department ORDER BY year)              AS change_vs_previous_year,
    100 * (CAST(spending AS DOUBLE) / LAG(spending) OVER (PARTITION BY department ORDER BY year) - 1) AS change_pct
FROM jan_oct
ORDER BY year, spending DESC;

CREATE OR REPLACE TABLE mart.category_contribution AS
WITH jan_oct AS (
    SELECT YEAR(order_date) AS year, category, SUM(purchase_value) AS spending,
           COUNT(DISTINCT customer_id) AS shoppers
    FROM core.fact_purchases
    WHERE MONTH(order_date) <= ${comparison_last_month} AND category IS NOT NULL
    GROUP BY ALL
)
SELECT
    j.year,
    j.category,
    c.department,
    c.category_type,
    c.is_panel,
    j.spending,
    j.shoppers,
    CAST(j.spending AS DOUBLE) / SUM(j.spending) OVER (PARTITION BY j.year)            AS share_of_labelled_spending,
    j.spending - LAG(j.spending) OVER (PARTITION BY j.category ORDER BY j.year)         AS change_vs_previous_year
FROM jan_oct AS j
JOIN core.dim_category AS c USING (category)
ORDER BY j.year, j.spending DESC;

-- ---------------------------------------------------------------------------
-- Pandemic-era comparison: comparable 12-month periods (descriptive only)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.pandemic_comparison AS
WITH periods (period_label, period_start, period_end) AS (
    VALUES ${pandemic_periods}
),
real_purchases AS (
    SELECT f.*, f.purchase_value * c.real_factor AS real_value
    FROM core.fact_purchases AS f
    JOIN core.cpi_monthly AS c ON c.month_start = DATE_TRUNC('month', f.order_date)
)
SELECT
    p.period_label,
    p.period_start,
    p.period_end,
    DATE_DIFF('day', p.period_start, p.period_end) + 1           AS days,
    COUNT(DISTINCT r.customer_id)                                AS active_accounts,
    COUNT(DISTINCT (r.customer_id, r.order_date))                AS purchase_days,
    SUM(r.quantity)                                              AS units,
    SUM(r.purchase_value)                                        AS spending_nominal,
    SUM(r.real_value)                                            AS spending_real,
    COUNT(DISTINCT (r.customer_id, r.order_date)) / COUNT(DISTINCT r.customer_id)  AS purchase_days_per_account,
    SUM(r.real_value) / COUNT(DISTINCT (r.customer_id, r.order_date))              AS real_spend_per_purchase_day,
    SUM(r.quantity) / COUNT(DISTINCT (r.customer_id, r.order_date))                AS units_per_purchase_day,
    COUNT(DISTINCT (r.customer_id, r.category)) FILTER (WHERE r.category IS NOT NULL)
        / COUNT(DISTINCT r.customer_id)                                            AS category_diversity
FROM periods AS p
JOIN real_purchases AS r ON r.order_date BETWEEN p.period_start AND p.period_end
GROUP BY p.period_label, p.period_start, p.period_end
ORDER BY p.period_start;

CREATE OR REPLACE TABLE mart.pandemic_department_share AS
WITH periods (period_label, period_start, period_end) AS (
    VALUES ${pandemic_periods}
)
SELECT
    p.period_label,
    p.period_start,
    COALESCE(c.department, 'Uncategorized')                                       AS department,
    SUM(f.purchase_value)                                                         AS spending_nominal,
    CAST(SUM(f.purchase_value) AS DOUBLE)
        / SUM(SUM(f.purchase_value)) OVER (PARTITION BY p.period_label)           AS spending_share
FROM periods AS p
JOIN core.fact_purchases AS f ON f.order_date BETWEEN p.period_start AND p.period_end
LEFT JOIN core.dim_category AS c USING (category)
GROUP BY p.period_label, p.period_start, COALESCE(c.department, 'Uncategorized')
ORDER BY p.period_start, spending_nominal DESC;
