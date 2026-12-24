-- 21_customer_value.sql
-- Phase 8: survey and account composition, RFM and customer value (spec
-- Sections 16-17). The seven approved survey fields are used for description
-- only, never as model features (A8). Survey-to-behaviour comparisons use the
-- latest 12 months (composition window); every analysed participant is included,
-- with zero activity if they bought nothing in it. Groups under the publication
-- minimum are flagged for suppression, with complementary suppression of counts.
--
-- Parameters: composition_start, composition_end, min_accounts_per_group,
-- rfm_cutoff_snapshot, rfm_quantiles (SQL list), segment_case (SQL CASE),
-- segment_order_case (SQL CASE), top_share, decline_ratio, shipping_state_filter.

-- ---------------------------------------------------------------------------
-- Account composition, latest 12 months
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TEMP TABLE composition_base AS
SELECT
    c.customer_id, c.is_shared_account,
    CASE WHEN c.is_shared_account THEN 'shared' WHEN NOT c.is_shared_account THEN 'individual'
         ELSE 'no survey response' END                     AS sharing_group,
    COALESCE(c.account_sharing, 'no survey response')      AS account_sharing,
    COALESCE(c.household_size, 'no survey response')       AS household_size,
    COALESCE(c.shopping_frequency, 'no survey response')   AS shopping_frequency,
    COALESCE(c.age_group, 'no survey response')            AS age_group,
    COALESCE(c.income_bracket, 'no survey response')       AS income_bracket,
    COALESCE(c.education, 'no survey response')            AS education,
    t.geo_tier, t.geo_tier_label,
    COALESCE(a.purchase_days, 0)  AS purchase_days,
    COALESCE(a.spending, 0)       AS spending,
    COALESCE(k.categories, 0)     AS categories
FROM core.dim_customer AS c
LEFT JOIN (
    SELECT customer_id, COUNT(*) AS purchase_days, SUM(spending) AS spending FROM core.fact_customer_day
    WHERE order_date BETWEEN DATE '${composition_start}' AND DATE '${composition_end}' GROUP BY 1
) AS a USING (customer_id)
LEFT JOIN (
    SELECT customer_id, COUNT(DISTINCT category) AS categories FROM core.fact_customer_category_day
    WHERE order_date BETWEEN DATE '${composition_start}' AND DATE '${composition_end}' GROUP BY 1
) AS k USING (customer_id)
LEFT JOIN stg.state_density AS t ON t.state = c.state
WHERE c.has_valid_purchase;

CREATE OR REPLACE TABLE mart.account_composition AS
WITH grouped AS (
    SELECT 'all participants' AS dimension, 'all' AS group_value, * FROM composition_base
    UNION ALL SELECT 'account sharing', sharing_group, * FROM composition_base
    UNION ALL SELECT 'people using the account', account_sharing, * FROM composition_base
    UNION ALL SELECT 'household size', household_size, * FROM composition_base
    UNION ALL SELECT 'self-reported shopping frequency', shopping_frequency, * FROM composition_base
    UNION ALL SELECT 'age group', age_group, * FROM composition_base
    UNION ALL SELECT 'income bracket', income_bracket, * FROM composition_base
    UNION ALL SELECT 'education', education, * FROM composition_base
    UNION ALL SELECT 'state density tier', COALESCE(geo_tier_label, 'not matched to a state'), * FROM composition_base
),
stats AS (
    SELECT dimension, group_value,
           COUNT(*)                                  AS participants,
           COUNT(*) FILTER (WHERE purchase_days > 0) AS active_participants,
           MEDIAN(purchase_days)                     AS median_purchase_days,
           AVG(purchase_days)                        AS mean_purchase_days,
           MEDIAN(spending)                          AS median_spending,
           AVG(spending)                             AS mean_spending,
           MEDIAN(categories)                        AS median_categories,
           AVG(categories)                           AS mean_categories,
           COUNT(*) < ${min_accounts_per_group}      AS is_suppressed,
           -- Data-quality groups (no survey response, state not matched) are reported as counts only: no figure
           -- about them is ever published, and their count needs no complementary suppression (owner, Phase 8).
           group_value IN ('no survey response', 'not matched to a state') AS is_data_quality_group
    FROM grouped GROUP BY 1, 2
)
SELECT *,
       -- Complementary suppression: if exactly one analytical group of a dimension is suppressed, the smallest
       -- other group's count is withheld too, so the suppressed count cannot be derived from the total.
       NOT is_suppressed
       AND SUM((is_suppressed AND NOT is_data_quality_group)::INT) OVER (PARTITION BY dimension) = 1
       AND participants = MIN(participants) FILTER (WHERE NOT is_suppressed) OVER (PARTITION BY dimension)
                                                     AS count_withheld_complementary
FROM stats;

CREATE OR REPLACE TABLE mart.sharing_by_household AS
SELECT household_size, sharing_group AS account_sharing,
       COUNT(*) AS participants,
       COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY household_size) AS share_of_household_size,
       COUNT(*) < ${min_accounts_per_group} AS is_suppressed
FROM composition_base GROUP BY 1, 2;

-- Self-reported frequency against observed purchase-days per month in the same 12 months.
CREATE OR REPLACE TABLE mart.frequency_agreement AS
SELECT shopping_frequency,
       CASE WHEN purchase_days < 60 THEN 'Less than 5 times per month'
            WHEN purchase_days <= 120 THEN '5 - 10 times per month'
            ELSE 'More than 10 times per month' END AS observed_frequency,
       COUNT(*) AS participants,
       COUNT(*) < ${min_accounts_per_group} AS is_suppressed
FROM composition_base GROUP BY 1, 2;

-- Shipping state is not a reliable measure of residence: shoppers shipping to more than one state.
CREATE OR REPLACE TABLE mart.multi_state_shipping AS
SELECT
    COUNT(*)                                                    AS shoppers_with_state,
    COUNT(*) FILTER (WHERE states > 1)                          AS shoppers_with_several_states,
    COUNT(*) FILTER (WHERE states > 1) / COUNT(*)               AS share_with_several_states
FROM (
    SELECT customer_id, COUNT(DISTINCT shipping_state) AS states
    FROM stg.purchases_valid
    WHERE shipping_state IS NOT NULL ${shipping_state_filter}
    GROUP BY customer_id
);

-- Latest top spending decile (all participants, latest 12 months): sharing composition (D-008).
CREATE OR REPLACE TABLE mart.top_decile_sharing AS
WITH ranked AS (
    SELECT *, ROW_NUMBER() OVER (ORDER BY spending DESC, customer_id) AS rank_desc, COUNT(*) OVER () AS accounts
    FROM composition_base
)
SELECT
    MAX(accounts)                                                                    AS participants,
    COUNT(*) FILTER (WHERE rank_desc <= CEIL(${top_share} * accounts))               AS top_accounts,
    COUNT(*) FILTER (WHERE rank_desc <= CEIL(${top_share} * accounts) AND is_shared_account) AS top_shared,
    AVG(is_shared_account::INT) FILTER (WHERE rank_desc <= CEIL(${top_share} * accounts))  AS top_shared_share,
    AVG(is_shared_account::INT)                                                      AS base_shared_share,
    AVG(is_shared_account::INT) FILTER (WHERE rank_desc <= CEIL(${top_share} * accounts))
        / AVG(is_shared_account::INT)                                                AS over_representation
FROM ranked;

-- ---------------------------------------------------------------------------
-- RFM snapshots (primary snapshots; monetary in real October 2022 dollars, A5)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE snap.rfm_inputs AS
SELECT s.snapshot_date, s.customer_id, s.recency_days, s.purchase_days_12m AS frequency,
       SUM(f.purchase_value * c.real_factor) AS monetary_real
FROM snap.customer_snapshot AS s
JOIN snap.snapshot_windows AS w USING (snapshot_date)
JOIN core.fact_purchases AS f ON f.customer_id = s.customer_id AND f.order_date BETWEEN w.history_start AND s.snapshot_date
JOIN core.cpi_monthly AS c ON c.month_start = DATE_TRUNC('month', f.order_date)
WHERE w.snapshot_kind = 'primary'
GROUP BY s.snapshot_date, s.customer_id, s.recency_days, s.purchase_days_12m;

CREATE OR REPLACE TABLE snap.rfm_cutoffs AS
SELECT
    DATE '${rfm_cutoff_snapshot}'                                   AS cutoff_snapshot,
    QUANTILE_DISC(recency_days, ${rfm_quantiles})                   AS recency_bounds,
    QUANTILE_DISC(frequency, ${rfm_quantiles})                      AS frequency_bounds,
    QUANTILE_DISC(monetary_real, ${rfm_quantiles})                  AS monetary_bounds
FROM snap.rfm_inputs
WHERE snapshot_date = DATE '${rfm_cutoff_snapshot}';

CREATE OR REPLACE TABLE snap.rfm_scores AS
WITH scored AS (
    SELECT i.*,
           -- lower recency is better: a value above more boundaries scores lower
           5 - len(list_filter(k.recency_bounds, lambda b: i.recency_days > b))        AS r_score,
           1 + len(list_filter(k.frequency_bounds, lambda b: i.frequency > b))         AS f_score,
           1 + len(list_filter(k.monetary_bounds, lambda b: i.monetary_real > b))      AS m_score
    FROM snap.rfm_inputs AS i CROSS JOIN snap.rfm_cutoffs AS k
)
SELECT *, ${segment_case} AS segment, ${segment_order_case} AS segment_order FROM scored;

CREATE OR REPLACE TABLE mart.rfm_segments AS
SELECT r.snapshot_date, r.segment_order, r.segment,
       COUNT(*)                                                    AS accounts,
       COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY r.snapshot_date) AS share_of_accounts,
       MEDIAN(r.recency_days)                                      AS median_recency_days,
       MEDIAN(r.frequency)                                         AS median_purchase_days,
       MEDIAN(r.monetary_real)                                     AS median_real_spending,
       SUM(r.monetary_real) / SUM(SUM(r.monetary_real)) OVER (PARTITION BY r.snapshot_date) AS share_of_real_spending,
       AVG(c.is_shared_account::INT)                               AS shared_share
FROM snap.rfm_scores AS r JOIN core.dim_customer AS c USING (customer_id)
GROUP BY r.snapshot_date, r.segment_order, r.segment;

-- Migration between consecutive snapshots, with a lapsed destination for accounts
-- that are no longer eligible (no purchase in the 12 months before the next snapshot).
CREATE OR REPLACE TABLE mart.rfm_migration AS
WITH snaps AS (
    SELECT snapshot_date, LEAD(snapshot_date) OVER (ORDER BY snapshot_date) AS next_snapshot
    FROM (SELECT DISTINCT snapshot_date FROM snap.rfm_scores)
)
SELECT
    b.snapshot_date                                  AS base_snapshot,
    s.next_snapshot,
    b.segment_order                                  AS base_segment_order,
    b.segment                                        AS base_segment,
    COALESCE(n.segment, 'Lapsed (no purchase in the last 12 months)') AS next_segment,
    COALESCE(n.segment_order, 99)                    AS next_segment_order,
    COUNT(*)                                         AS accounts,
    COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY b.snapshot_date, b.segment) AS row_share
FROM snap.rfm_scores AS b
JOIN snaps AS s ON s.snapshot_date = b.snapshot_date AND s.next_snapshot IS NOT NULL
LEFT JOIN snap.rfm_scores AS n ON n.snapshot_date = s.next_snapshot AND n.customer_id = b.customer_id
GROUP BY 1, 2, 3, 4, 5, 6;

-- ---------------------------------------------------------------------------
-- Customer value with the A10 outlier sensitivity (evaluated primary snapshots)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TEMP TABLE value_records AS
SELECT w.snapshot_date, f.customer_id, f.order_date <= w.snapshot_date AS is_history,
       f.purchase_value AS nominal_value, f.purchase_value * c.real_factor AS real_value,
       f.is_extreme_quantity OR f.is_abnormal_price AS is_flagged
FROM snap.snapshot_windows AS w
JOIN core.fact_purchases AS f ON f.order_date BETWEEN w.history_start AND w.outcome_end
JOIN core.cpi_monthly AS c ON c.month_start = DATE_TRUNC('month', f.order_date)
WHERE w.snapshot_kind = 'primary' AND NOT w.is_scoring_only;

CREATE OR REPLACE TEMP TABLE value_by_account AS
WITH variants AS (
    SELECT snapshot_date, customer_id, is_history, 1 AS variant_order, 'original (nominal)' AS variant, nominal_value AS value
    FROM value_records
    UNION ALL SELECT snapshot_date, customer_id, is_history, 2, 'original (real)', real_value FROM value_records
    UNION ALL SELECT snapshot_date, customer_id, is_history, 3, 'excluding flagged records (real)',
                     CASE WHEN is_flagged THEN 0 ELSE real_value END FROM value_records
    UNION ALL SELECT v.snapshot_date, v.customer_id, v.is_history, k.variant_order,
                     'winsorized at ' || k.label || ' (real)', LEAST(v.real_value, k.cap_real_dollars)
              FROM value_records AS v
              CROSS JOIN (SELECT *, 3 + CAST(ROW_NUMBER() OVER (ORDER BY percentile) AS INTEGER) AS variant_order
                          FROM mart.winsorization_caps) AS k
)
SELECT s.snapshot_date, s.customer_id, v.variant_order, v.variant,
       COALESCE(SUM(v.value) FILTER (WHERE v.is_history), 0)     AS base_value,
       COALESCE(SUM(v.value) FILTER (WHERE NOT v.is_history), 0) AS next_value
FROM snap.customer_snapshot AS s
JOIN variants AS v ON v.snapshot_date = s.snapshot_date AND v.customer_id = s.customer_id
GROUP BY 1, 2, 3, 4;

CREATE OR REPLACE TABLE mart.customer_value AS
WITH ranked AS (
    SELECT a.*, c.is_shared_account,
           ROW_NUMBER() OVER (PARTITION BY a.snapshot_date, a.variant_order ORDER BY a.base_value DESC, a.customer_id) AS base_rank,
           ROW_NUMBER() OVER (PARTITION BY a.snapshot_date, a.variant_order ORDER BY a.next_value DESC, a.customer_id) AS next_rank,
           COUNT(*) OVER (PARTITION BY a.snapshot_date, a.variant_order) AS accounts
    FROM value_by_account AS a JOIN core.dim_customer AS c USING (customer_id)
),
flagged AS (
    SELECT *, base_rank <= CEIL(${top_share} * accounts) AS is_top, next_rank <= CEIL(${top_share} * accounts) AS is_next_top
    FROM ranked
)
SELECT
    snapshot_date, variant_order, variant,
    MAX(accounts)                                                                   AS accounts,
    SUM(base_value)                                                                 AS base_spending,
    SUM(next_value)                                                                 AS next_year_spending,
    COUNT(*) FILTER (WHERE is_top)                                                  AS top_accounts,
    SUM(base_value) FILTER (WHERE is_top) / SUM(base_value)                         AS top_share_of_base_spending,
    SUM(next_value) FILTER (WHERE is_top) / SUM(next_value)                         AS top_share_of_next_year_spending,
    COUNT(*) FILTER (WHERE is_top AND is_next_top) / COUNT(*) FILTER (WHERE is_top) AS persistence,
    COUNT(*) FILTER (WHERE is_top AND is_shared_account)                            AS top_shared,
    COUNT(*) FILTER (WHERE is_top AND is_shared_account) / COUNT(*) FILTER (WHERE is_top) AS top_shared_share,
    SUM(next_value) FILTER (WHERE is_top AND is_shared_account) / SUM(next_value) FILTER (WHERE is_top)
                                                                                    AS shared_share_of_top_next_year_spending,
    COUNT(*) FILTER (WHERE is_top AND next_value < ${decline_ratio} * base_value)   AS top_declining,
    COUNT(*) FILTER (WHERE is_top AND next_value < ${decline_ratio} * base_value) / COUNT(*) FILTER (WHERE is_top)
                                                                                    AS top_declining_share
FROM flagged
GROUP BY snapshot_date, variant_order, variant
ORDER BY snapshot_date, variant_order;
