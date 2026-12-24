-- 23_forecasting.sql
-- Phase 10: baseline demand forecasts (spec Section 20).
--
-- Measure: monthly customer-category purchase-days (an account buying in a category
-- on a day counts once). Panel: categories with at least the minimum number of
-- distinct shoppers in every panel year (2018 and 2019), so eligibility uses only
-- data from before the first forecast month. Complete category-month grid with zero
-- months filled (every participant's history covers the whole window).
--
-- Four baselines, each a rolling one-step-ahead forecast from earlier months only:
--   previous month         actual of the month before
--   previous-year month    actual of the same month a year before (seasonal_lag months)
--   moving average         mean of the ma_months months before
--   blend                  blend_weight x previous-year month + (1 - blend_weight) x moving average
--
-- Labelling sensitivity: the share of records with a category label rises every year
-- (missing categories fall from about 10% of 2018 records to about 1% in 2022), which
-- raises named-category counts without any change in demand. Each forecast is also
-- given in a labelling-adjusted form: every month it uses is rescaled to the
-- forecast month's labelled-record share, assuming unlabelled records are spread
-- across categories in proportion to their purchase-days. Sensitivity only.
--
-- Both label versions ('source' = original labels, 'analysis' = merged gift-card labels).
-- Method by category type (owner, Phase 10 approval): each type's method is chosen on
-- one period (choose_on) and judged on a later one (evaluate_on); the evaluation
-- period's own per-type winners are kept as description only.
--
-- Parameters: forecast_panel_years (SQL list), panel_year_count, forecast_min_shoppers,
-- ma_months, seasonal_lag, blend_weight, evaluation_start, evaluation_end, choose_on,
-- evaluate_on. The temp
-- table forecast_periods (period_order, period, period_type, start_date, end_date) is
-- created by src/forecasting.py from config.yaml before this script runs.

CREATE OR REPLACE TEMP TABLE forecast_days AS
SELECT DISTINCT 'source' AS label_version, source_category AS category, customer_id, order_date
FROM core.fact_purchases WHERE source_category IS NOT NULL
UNION ALL
SELECT 'analysis', category, customer_id, order_date FROM core.fact_customer_category_day;

-- ---------------------------------------------------------------------------
-- Panel: at least the minimum number of distinct shoppers in every panel year
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.forecast_panel AS
WITH yearly AS (
    SELECT label_version, category, YEAR(order_date) AS year, COUNT(DISTINCT customer_id) AS shoppers
    FROM forecast_days
    WHERE YEAR(order_date) IN ${forecast_panel_years}
    GROUP BY label_version, category, YEAR(order_date)
)
SELECT
    y.label_version,
    y.category,
    MIN(y.shoppers)                               AS min_yearly_shoppers,
    COALESCE(ANY_VALUE(t.category_type), 'not typed') AS category_type
FROM yearly AS y
LEFT JOIN core.category_types AS t ON t.category = y.category
GROUP BY y.label_version, y.category
HAVING COUNT(*) = ${panel_year_count} AND MIN(y.shoppers) >= ${forecast_min_shoppers}
ORDER BY y.label_version, y.category;

-- ---------------------------------------------------------------------------
-- Labelled-record share by month (all valid records in the window)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.forecast_labelling AS
SELECT
    m.month_start,
    COUNT(p.order_date)                                       AS records,
    COUNT(p.order_date) FILTER (WHERE p.source_category IS NULL) AS missing_category_records,
    COUNT(p.order_date) FILTER (WHERE p.source_category IS NULL) / NULLIF(COUNT(p.order_date), 0)
                                                              AS missing_category_rate,
    1 - COALESCE(COUNT(p.order_date) FILTER (WHERE p.source_category IS NULL) / NULLIF(COUNT(p.order_date), 0), 0)
                                                              AS labelled_share
FROM (SELECT DISTINCT month_start FROM core.dim_date) AS m
LEFT JOIN core.fact_purchases AS p ON CAST(DATE_TRUNC('month', p.order_date) AS DATE) = m.month_start
GROUP BY m.month_start
ORDER BY m.month_start;

-- ---------------------------------------------------------------------------
-- Complete category-month grid
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.forecast_grid AS
WITH months AS (
    SELECT DISTINCT month_start FROM core.dim_date
),
monthly AS (
    SELECT
        d.label_version,
        d.category,
        CAST(DATE_TRUNC('month', d.order_date) AS DATE)  AS month_start,
        COUNT(*)                                         AS purchase_days,
        COUNT(DISTINCT d.customer_id)                    AS shoppers
    FROM forecast_days AS d
    JOIN mart.forecast_panel AS p ON p.label_version = d.label_version AND p.category = d.category
    GROUP BY 1, 2, 3
)
SELECT
    p.label_version,
    p.category,
    m.month_start,
    COALESCE(x.purchase_days, 0)  AS purchase_days,   -- customer-category purchase-days
    COALESCE(x.shoppers, 0)       AS shoppers          -- distinct accounts; never add across months
FROM mart.forecast_panel AS p
CROSS JOIN months AS m
LEFT JOIN monthly AS x
       ON x.label_version = p.label_version AND x.category = p.category AND x.month_start = m.month_start
ORDER BY p.label_version, p.category, m.month_start;

-- ---------------------------------------------------------------------------
-- Rolling one-step-ahead forecasts (the grid is complete, so rows are months)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TEMP TABLE forecast_wide AS
WITH g AS (
    SELECT g.*, l.labelled_share
    FROM mart.forecast_grid AS g
    JOIN mart.forecast_labelling AS l USING (month_start)
),
f AS (
    SELECT
        g.*,
        LAG(purchase_days, 1) OVER w                                   AS previous_month,
        LAG(purchase_days, ${seasonal_lag}) OVER w                     AS previous_year_month,
        CASE WHEN COUNT(*) OVER (w ROWS BETWEEN ${ma_months} PRECEDING AND 1 PRECEDING) = ${ma_months}
             THEN AVG(purchase_days) OVER (w ROWS BETWEEN ${ma_months} PRECEDING AND 1 PRECEDING) END
                                                                       AS moving_average,
        -- labelling-adjusted inputs: each earlier month rescaled to this month's labelled share
        LAG(purchase_days / labelled_share, 1) OVER w * labelled_share AS previous_month_adjusted,
        LAG(purchase_days / labelled_share, ${seasonal_lag}) OVER w * labelled_share
                                                                       AS previous_year_month_adjusted,
        CASE WHEN COUNT(*) OVER (w ROWS BETWEEN ${ma_months} PRECEDING AND 1 PRECEDING) = ${ma_months}
             THEN AVG(purchase_days / labelled_share) OVER (w ROWS BETWEEN ${ma_months} PRECEDING AND 1 PRECEDING)
                  * labelled_share END                                 AS moving_average_adjusted
    FROM g
    WINDOW w AS (PARTITION BY label_version, category ORDER BY month_start)
)
SELECT
    *,
    ${blend_weight} * previous_year_month + (1 - ${blend_weight}) * moving_average                    AS blend,
    ${blend_weight} * previous_year_month_adjusted + (1 - ${blend_weight}) * moving_average_adjusted  AS blend_adjusted
FROM f;

CREATE OR REPLACE TABLE mart.fact_forecast AS
WITH long AS (
    SELECT label_version, category, month_start, purchase_days, shoppers,
           1 AS method_order, 'previous month' AS method, previous_month AS forecast,
           previous_month_adjusted AS forecast_labelling_adjusted
    FROM forecast_wide
    UNION ALL
    SELECT label_version, category, month_start, purchase_days, shoppers,
           2, 'previous-year month', previous_year_month, previous_year_month_adjusted
    FROM forecast_wide
    UNION ALL
    SELECT label_version, category, month_start, purchase_days, shoppers,
           3, '3-month moving average', moving_average, moving_average_adjusted
    FROM forecast_wide
    UNION ALL
    SELECT label_version, category, month_start, purchase_days, shoppers,
           4, 'blend (previous-year month and moving average)', blend, blend_adjusted
    FROM forecast_wide
)
SELECT
    label_version,
    category,
    month_start,
    method_order,
    method,
    purchase_days                    AS actual,
    shoppers                         AS actual_shoppers,
    CAST(forecast AS DOUBLE)         AS forecast,
    CAST(forecast - purchase_days AS DOUBLE)       AS error,          -- positive = over-forecast
    CAST(ABS(forecast - purchase_days) AS DOUBLE)  AS abs_error,
    CAST(forecast_labelling_adjusted AS DOUBLE)    AS forecast_labelling_adjusted
FROM long
WHERE month_start BETWEEN DATE '${evaluation_start}' AND DATE '${evaluation_end}'
ORDER BY label_version, category, month_start, method_order;

-- ---------------------------------------------------------------------------
-- Accuracy by period: all panel categories, then by frozen category type
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.forecast_accuracy AS
WITH scoped AS (
    SELECT f.*, 'all panel categories' AS scope, 0 AS scope_order FROM mart.fact_forecast AS f
    UNION ALL
    SELECT f.*, p.category_type, 1 FROM mart.fact_forecast AS f
    JOIN mart.forecast_panel AS p USING (label_version, category)
)
SELECT
    s.label_version,
    s.scope_order,
    s.scope,
    p.period_order,
    p.period,
    p.period_type,
    s.method_order,
    s.method,
    COUNT(DISTINCT s.category)                          AS categories,
    COUNT(DISTINCT s.month_start)                       AS months,
    COUNT(*)                                            AS category_months,
    SUM(s.actual)                                       AS actual_total,
    SUM(s.forecast)                                     AS forecast_total,
    SUM(s.abs_error) / NULLIF(SUM(s.actual), 0)         AS wape,
    AVG(s.abs_error)                                    AS mae,
    SUM(s.error) / NULLIF(SUM(s.actual), 0)             AS bias,
    SUM(ABS(s.forecast_labelling_adjusted - s.actual)) / NULLIF(SUM(s.actual), 0) AS wape_labelling_adjusted,
    SUM(s.forecast_labelling_adjusted - s.actual) / NULLIF(SUM(s.actual), 0)      AS bias_labelling_adjusted
FROM scoped AS s
JOIN forecast_periods AS p ON s.month_start BETWEEN p.start_date AND p.end_date
GROUP BY ALL
ORDER BY s.label_version, s.scope_order, s.scope, p.period_order, s.method_order;

-- ---------------------------------------------------------------------------
-- Monthly errors over all panel categories
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.forecast_monthly AS
SELECT
    f.label_version,
    f.month_start,
    f.method_order,
    f.method,
    SUM(f.actual)                                 AS actual_total,
    SUM(f.forecast)                               AS forecast_total,
    SUM(f.abs_error) / NULLIF(SUM(f.actual), 0)   AS wape,
    SUM(f.error) / NULLIF(SUM(f.actual), 0)       AS bias,
    SUM(f.forecast_labelling_adjusted - f.actual) / NULLIF(SUM(f.actual), 0) AS bias_labelling_adjusted,
    ANY_VALUE(l.missing_category_rate)            AS missing_category_rate
FROM mart.fact_forecast AS f
JOIN mart.forecast_labelling AS l USING (month_start)
GROUP BY f.label_version, f.month_start, f.method_order, f.method
ORDER BY f.label_version, f.month_start, f.method_order;

-- ---------------------------------------------------------------------------
-- Method by category type: chosen on one period, judged on a later one
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.forecast_type_choice AS
WITH choice AS (
    SELECT label_version, scope AS category_type, method_order, method, wape AS choice_wape
    FROM mart.forecast_accuracy
    WHERE scope_order = 1 AND period = '${choose_on}'
    QUALIFY ROW_NUMBER() OVER (PARTITION BY label_version, scope ORDER BY wape, method_order) = 1
),
evaluation AS (
    SELECT label_version, scope AS category_type, method_order, method, wape, bias
    FROM mart.forecast_accuracy
    WHERE period = '${evaluate_on}'
),
evaluation_best AS (     -- picked on the evaluation period itself: description only
    SELECT * FROM evaluation
    QUALIFY ROW_NUMBER() OVER (PARTITION BY label_version, category_type ORDER BY wape, method_order) = 1
),
by_type AS (
    SELECT
        c.label_version, 1 AS scope_order, c.category_type AS scope, c.method_order AS chosen_method_order,
        c.method AS chosen_method, c.choice_wape, e.wape AS evaluation_wape, e.bias AS evaluation_bias
    FROM choice AS c
    JOIN evaluation AS e USING (label_version, category_type, method_order)
),
combined AS (            -- every panel category forecast with its type's chosen method
    SELECT
        f.label_version,
        SUM(f.abs_error) FILTER (WHERE p.period = '${choose_on}')
            / NULLIF(SUM(f.actual) FILTER (WHERE p.period = '${choose_on}'), 0)    AS choice_wape,
        SUM(f.abs_error) FILTER (WHERE p.period = '${evaluate_on}')
            / NULLIF(SUM(f.actual) FILTER (WHERE p.period = '${evaluate_on}'), 0)  AS evaluation_wape,
        SUM(f.error) FILTER (WHERE p.period = '${evaluate_on}')
            / NULLIF(SUM(f.actual) FILTER (WHERE p.period = '${evaluate_on}'), 0)  AS evaluation_bias
    FROM mart.fact_forecast AS f
    JOIN mart.forecast_panel AS fp USING (label_version, category)
    JOIN choice AS c ON c.label_version = f.label_version AND c.category_type = fp.category_type
                    AND c.method_order = f.method_order
    JOIN forecast_periods AS p ON f.month_start BETWEEN p.start_date AND p.end_date
    WHERE p.period IN ('${choose_on}', '${evaluate_on}')
    GROUP BY f.label_version
),
rows_ AS (
    SELECT * FROM by_type
    UNION ALL
    SELECT label_version, 0, 'all panel categories', NULL, 'each type''s chosen method', choice_wape,
           evaluation_wape, evaluation_bias
    FROM combined
)
SELECT
    r.label_version,
    r.scope_order,
    r.scope,
    '${choose_on}'           AS chosen_on,
    r.chosen_method_order,
    r.chosen_method,
    r.choice_wape,
    '${evaluate_on}'         AS evaluated_on,
    r.evaluation_wape,
    r.evaluation_bias,
    bl.wape                  AS evaluation_wape_blend,
    bl.bias                  AS evaluation_bias_blend,
    eb.method                AS evaluation_best_method,      -- description only
    eb.wape                  AS evaluation_best_wape         -- description only
FROM rows_ AS r
LEFT JOIN evaluation AS bl ON bl.label_version = r.label_version AND bl.category_type = r.scope AND bl.method_order = 4
LEFT JOIN evaluation_best AS eb ON eb.label_version = r.label_version AND eb.category_type = r.scope
ORDER BY r.label_version, r.scope_order, r.scope;

-- ---------------------------------------------------------------------------
-- Panel structure: accounts join over time, few leave (every participant still
-- held an active account at collection), so lagged forecasts under-forecast
-- partly by design. Describes the panel, not market demand.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.panel_structure AS
WITH accounts AS (
    SELECT customer_id, MIN(YEAR(order_date)) AS first_year, MAX(YEAR(order_date)) AS last_year
    FROM core.fact_customer_day
    GROUP BY customer_id
),
years AS (
    SELECT DISTINCT year FROM core.dim_date
),
panel_days AS (
    SELECT label_version, YEAR(month_start) AS year, SUM(purchase_days) AS purchase_days
    FROM mart.forecast_grid
    GROUP BY 1, 2
)
SELECT
    y.year,
    (SELECT COUNT(*) FROM accounts WHERE first_year = y.year)                           AS first_observed,
    (SELECT COUNT(*) FROM accounts WHERE last_year = y.year)                            AS last_observed,
    (SELECT COUNT(*) FROM accounts WHERE first_year <= y.year)                          AS joined_by_year_end,
    (SELECT COUNT(DISTINCT customer_id) FROM core.fact_customer_day WHERE YEAR(order_date) = y.year) AS active_accounts,
    (SELECT purchase_days FROM panel_days WHERE label_version = 'analysis' AND year = y.year) AS panel_purchase_days_merged,
    (SELECT purchase_days FROM panel_days WHERE label_version = 'source' AND year = y.year)   AS panel_purchase_days_original
FROM years AS y
ORDER BY y.year;
