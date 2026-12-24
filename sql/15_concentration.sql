-- 15_concentration.sql
-- Phase 4: spending concentration and top-spender persistence over 12-month
-- windows ending on each primary snapshot date, with the outlier sensitivity of
-- amendment A10 (decision D-025):
--   original (nominal)           primary result
--   original (real)              October 2022 dollars, the basis of the variants below
--   excluding flagged records    records flagged in Phase 2 as extreme quantities or abnormal prices removed
--   winsorized at pXX            record-level real purchase value capped at the pXX percentile of all
--                                valid records in the window (one cap for every year)
-- Every variant ranks the same accounts: those with a valid record in the window.
-- Top k%: the first CEIL(k x accounts) accounts by spending (ties broken by
-- customer_id). Gini from the accounts sorted by spending.
--
-- Parameters: windows (VALUES list: window end, window start), cap_selects (one
-- constant-percentile SELECT per winsorization percentile, from config), top_shares
-- (VALUES list), persistence_top_share.

CREATE OR REPLACE TABLE mart.winsorization_caps AS
WITH real_values AS (
    SELECT f.purchase_value * c.real_factor AS real_value
    FROM core.fact_purchases AS f
    JOIN core.cpi_monthly AS c ON c.month_start = DATE_TRUNC('month', f.order_date)
)
${cap_selects}
ORDER BY percentile;

CREATE OR REPLACE TEMP TABLE concentration_accounts AS
WITH windows (window_end, window_start) AS (
    VALUES ${windows}
),
records AS (
    SELECT
        w.window_end,
        f.customer_id,
        f.purchase_value                                         AS nominal_value,
        f.purchase_value * c.real_factor                         AS real_value,
        f.is_extreme_quantity OR f.is_abnormal_price             AS is_flagged
    FROM windows AS w
    JOIN core.fact_purchases AS f ON f.order_date BETWEEN w.window_start AND w.window_end
    JOIN core.cpi_monthly AS c ON c.month_start = DATE_TRUNC('month', f.order_date)
),
variants AS (
    SELECT window_end, customer_id, 'original (nominal)' AS variant, nominal_value AS value FROM records
    UNION ALL
    SELECT window_end, customer_id, 'original (real)', real_value FROM records
    UNION ALL
    SELECT window_end, customer_id, 'excluding flagged records (real)',
           CASE WHEN is_flagged THEN 0 ELSE real_value END FROM records
    UNION ALL
    SELECT r.window_end, r.customer_id, 'winsorized at ' || k.label || ' (real)',
           LEAST(r.real_value, k.cap_real_dollars)
    FROM records AS r CROSS JOIN mart.winsorization_caps AS k
)
SELECT
    window_end,
    variant,
    customer_id,
    SUM(value)                                                                             AS spending,
    ROW_NUMBER() OVER (PARTITION BY window_end, variant ORDER BY SUM(value) DESC, customer_id) AS rank_desc,
    COUNT(*) OVER (PARTITION BY window_end, variant)                                       AS accounts
FROM variants
GROUP BY window_end, variant, customer_id;

CREATE OR REPLACE TABLE mart.spending_concentration AS
SELECT
    window_end,
    variant,
    MAX(accounts)                                                             AS active_accounts,
    SUM(spending)                                                             AS total_spending,
    -- Gini with accounts in ascending order: i = accounts - rank_desc + 1
    2 * SUM((accounts - rank_desc + 1) * spending) / (MAX(accounts) * SUM(spending))
        - (MAX(accounts) + 1.0) / MAX(accounts)                               AS gini
FROM concentration_accounts
GROUP BY window_end, variant
ORDER BY window_end, variant;

CREATE OR REPLACE TABLE mart.spending_concentration_shares AS
SELECT
    a.window_end,
    a.variant,
    t.top_share,
    CAST(CEIL(t.top_share * MAX(a.accounts)) AS BIGINT)                                      AS accounts_in_group,
    SUM(a.spending) FILTER (WHERE a.rank_desc <= CEIL(t.top_share * a.accounts)) / SUM(a.spending) AS spending_share
FROM concentration_accounts AS a
CROSS JOIN (VALUES ${top_shares}) AS t(top_share)
GROUP BY a.window_end, a.variant, t.top_share
ORDER BY a.window_end, a.variant, t.top_share;

-- Concentration curve: cumulative spending share by account decile (top decile first).
CREATE OR REPLACE TABLE mart.concentration_curve AS
SELECT
    window_end,
    variant,
    CAST(CEIL(10.0 * rank_desc / accounts) AS INTEGER)                       AS account_decile,
    SUM(SUM(spending)) OVER (PARTITION BY window_end, variant ORDER BY CAST(CEIL(10.0 * rank_desc / accounts) AS INTEGER))
        / SUM(SUM(spending)) OVER (PARTITION BY window_end, variant)          AS cumulative_spending_share
FROM concentration_accounts
WHERE variant IN ('original (nominal)', 'original (real)')
GROUP BY window_end, variant, account_decile
ORDER BY window_end, variant, account_decile;

-- Top-spender persistence: base-window top accounts still in the next window's top group.
-- Ranked in real (October 2022) dollars, because it compares different years (owner, Phase 8 approval).
CREATE OR REPLACE TABLE mart.top_spender_persistence AS
WITH top AS (
    SELECT window_end, customer_id, rank_desc <= CEIL(${persistence_top_share} * accounts) AS is_top, accounts
    FROM concentration_accounts
    WHERE variant = 'original (real)'
),
pairs AS (
    SELECT DISTINCT b.window_end AS base_window_end,
           (SELECT MIN(window_end) FROM top AS n WHERE n.window_end > b.window_end) AS next_window_end
    FROM top AS b
)
SELECT
    p.base_window_end,
    p.next_window_end,
    ${persistence_top_share}                                                   AS top_share,
    MAX(b.accounts)                                                            AS base_active_accounts,
    COUNT(*) FILTER (WHERE b.is_top)                                           AS base_top_accounts,
    COUNT(*) FILTER (WHERE b.is_top AND n.customer_id IS NOT NULL)             AS still_active_next,
    COUNT(*) FILTER (WHERE b.is_top AND n.is_top)                              AS still_top_next,
    COUNT(*) FILTER (WHERE b.is_top AND n.is_top) / COUNT(*) FILTER (WHERE b.is_top) AS persistence_share
FROM pairs AS p
JOIN top AS b ON b.window_end = p.base_window_end
LEFT JOIN top AS n ON n.window_end = p.next_window_end AND n.customer_id = b.customer_id
WHERE p.next_window_end IS NOT NULL
GROUP BY p.base_window_end, p.next_window_end
ORDER BY p.base_window_end;
