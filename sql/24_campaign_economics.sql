-- 24_campaign_economics.sql
-- Phase 11: observed inputs for the campaign simulator (spec Section 21; owner's
-- simulator inputs, D-055). Observed with no new intervention; every margin, cost,
-- discount and treatment effect is a labelled assumption applied later in Python.
--
--   control purchase rate  share of targeted accounts that bought in their selected
--                          category within the outcome window after the snapshot
--                          (the experiment's outcome window, not 12 months)
--   targeting              the Phase 9 replenishable backtest: one category per account
--                          (the account's candidate with the lowest predicted return
--                          probability), accounts ranked from least to most likely to
--                          return; the top share at each depth is targeted
--   purchase value         spending per customer-category purchase-day in the targeted
--                          category type over the history window before the snapshot
-- Merged gift-card labels (main figures, D-046).
--
-- Parameters: evaluation_snapshot, outcome_window_days, targeting_model,
-- targeting_category_type, value_start, depths (SQL list of decimals).

CREATE OR REPLACE TABLE model.economics_ranking AS
WITH candidates AS (
    SELECT p.customer_id, p.category, p.probability
    FROM model.relationship_predictions AS p
    JOIN model.relationship_features AS f USING (snapshot_date, label_version, customer_id, category)
    WHERE p.snapshot_date = DATE '${evaluation_snapshot}'
      AND p.label_version = 'analysis'
      AND p.objective = 'annual'
      AND p.model = '${targeting_model}'
      AND f.category_type = '${targeting_category_type}'
),
picks AS (           -- each account's candidate it is least likely to return to
    SELECT * FROM candidates
    QUALIFY ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY probability, category) = 1
)
SELECT
    p.customer_id,
    p.category                                                          AS picked_category,
    p.probability                                                       AS predicted_return_12m,
    ROW_NUMBER() OVER (ORDER BY p.probability, p.customer_id)           AS lapse_rank,
    COUNT(*) OVER ()                                                    AS candidate_accounts,
    EXISTS (SELECT 1 FROM core.fact_customer_category_day AS d
            WHERE d.customer_id = p.customer_id AND d.category = p.category
              AND d.order_date > DATE '${evaluation_snapshot}'
              AND d.order_date <= DATE '${evaluation_snapshot}' + INTERVAL ${outcome_window_days} DAY)
                                                                        AS returned_in_window,
    EXISTS (SELECT 1 FROM core.fact_customer_category_day AS d
            WHERE d.customer_id = p.customer_id AND d.category = p.category
              AND d.order_date > DATE '${evaluation_snapshot}'
              AND d.order_date <= DATE '${evaluation_snapshot}' + INTERVAL 1 YEAR)
                                                                        AS returned_12m
FROM picks AS p
ORDER BY lapse_rank;

CREATE OR REPLACE TABLE mart.economics_control_rates AS
WITH depths AS (
    SELECT UNNEST(${depths}) AS depth
),
cut AS (
    SELECT
        d.depth,
        CAST(ROUND(d.depth * MAX(r.candidate_accounts)) AS BIGINT) AS accounts,
        MAX(r.candidate_accounts)                                  AS candidate_accounts
    FROM depths AS d CROSS JOIN model.economics_ranking AS r
    GROUP BY d.depth
),
rates AS (
    SELECT
        c.depth,
        c.candidate_accounts,
        c.accounts,
        COUNT(*) FILTER (WHERE r.returned_in_window)        AS returned_in_window,
        AVG(r.returned_in_window::INT)                      AS control_rate,
        AVG(r.returned_12m::INT)                            AS return_rate_12m,
        AVG(r.predicted_return_12m)                         AS mean_predicted_return_12m
    FROM cut AS c
    JOIN model.economics_ranking AS r ON r.lapse_rank <= c.accounts
    GROUP BY c.depth, c.candidate_accounts, c.accounts
)
SELECT
    depth,
    candidate_accounts,
    accounts,
    returned_in_window,
    control_rate,
    -- accounts added since the previous depth, and their own rate
    accounts - COALESCE(LAG(accounts) OVER (ORDER BY depth), 0)                          AS added_accounts,
    (returned_in_window - COALESCE(LAG(returned_in_window) OVER (ORDER BY depth), 0))
        / NULLIF(accounts - COALESCE(LAG(accounts) OVER (ORDER BY depth), 0), 0)        AS added_accounts_rate,
    return_rate_12m,
    mean_predicted_return_12m,
    ${outcome_window_days}                                                               AS outcome_window_days
FROM rates
ORDER BY depth;

CREATE OR REPLACE TABLE mart.economics_purchase_value AS
SELECT
    '${targeting_category_type}'                     AS category_type,
    DATE '${value_start}'                             AS window_start,
    DATE '${evaluation_snapshot}'                     AS window_end,
    COUNT(*)                                          AS purchase_days,
    COUNT(DISTINCT d.customer_id)                     AS accounts,
    CAST(AVG(d.spending) AS DOUBLE)                   AS mean_spending,
    CAST(STDDEV_SAMP(d.spending) AS DOUBLE)           AS sd_spending,
    CAST(MEDIAN(d.spending) AS DOUBLE)                AS median_spending
FROM core.fact_customer_category_day AS d
JOIN core.category_types AS t ON t.category = d.category AND t.category_type = '${targeting_category_type}'
WHERE d.order_date BETWEEN DATE '${value_start}' AND DATE '${evaluation_snapshot}';
