-- 18_inactivity.sql
-- Phase 6: inactivity thresholds, activity elsewhere, overdue rules 1-7,
-- extended-history comparison, the effect of older missing categories and
-- same-product returns (spec Sections 11-14). Evaluated snapshots only.
--
-- Non-return = no purchase in the same category (or anywhere, for accounts) in the
-- 12 calendar months after the snapshot. For each rule: flagged, non-return
-- precision (flagged non-returners / flagged), recall (flagged non-returners / all
-- non-returners), prevalence (non-returners / eligible) and lift (precision /
-- prevalence). Ranking rules are also compared at the 90-day rule's volume, scored
-- by expected precision across ties at the cut-off (A4, D-016).
--
-- Parameters: thresholds (VALUES list), primary_threshold, active_elsewhere_days,
-- calibration_snapshots (SQL list), calibration_min_per_class.

-- ---------------------------------------------------------------------------
-- Thresholds 30-270, relationship and account level
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.inactivity_thresholds AS
WITH thresholds (threshold_days) AS (
    VALUES ${thresholds}
),
units AS (
    SELECT 'relationship' AS level, s.label_version, s.snapshot_date, s.recency_days, o.returned_12m
    FROM snap.category_snapshot AS s
    JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
    UNION ALL
    SELECT 'account', 'all purchases', s.snapshot_date, s.recency_days, o.returned_12m
    FROM snap.customer_snapshot AS s
    JOIN outcome.customer_outcome AS o USING (snapshot_date, customer_id)
)
SELECT
    u.level, u.label_version, u.snapshot_date, t.threshold_days,
    COUNT(*)                                                                       AS eligible,
    COUNT(*) FILTER (WHERE NOT u.returned_12m)                                     AS nonreturners,
    COUNT(*) FILTER (WHERE u.recency_days >= t.threshold_days)                     AS flagged,
    COUNT(*) FILTER (WHERE u.recency_days >= t.threshold_days AND u.returned_12m)  AS flagged_returned,
    COUNT(*) FILTER (WHERE u.recency_days >= t.threshold_days AND NOT u.returned_12m) AS flagged_nonreturned
FROM units AS u
CROSS JOIN thresholds AS t
GROUP BY u.level, u.label_version, u.snapshot_date, t.threshold_days;

CREATE OR REPLACE TABLE mart.inactivity_thresholds AS
SELECT
    *,
    CASE WHEN flagged > 0 THEN flagged_nonreturned / flagged END                          AS precision,
    CASE WHEN nonreturners > 0 THEN flagged_nonreturned / nonreturners END                AS recall,
    nonreturners / eligible                                                               AS prevalence,
    CASE WHEN flagged > 0 AND nonreturners > 0 THEN
        (flagged_nonreturned / flagged) / (nonreturners / eligible) END                   AS lift
FROM mart.inactivity_thresholds;

-- ---------------------------------------------------------------------------
-- Activity elsewhere (D-009): an account with an inactive category that made any
-- purchase (uncategorized included) in the last active_elsewhere_days days
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.active_elsewhere AS
SELECT
    s.snapshot_date,
    s.label_version,
    COUNT(*)                                                                                    AS eligible_relationships,
    COUNT(DISTINCT s.customer_id)                                                               AS eligible_accounts,
    COUNT(*) FILTER (WHERE s.recency_days >= ${primary_threshold})                              AS inactive_relationships,
    COUNT(*) FILTER (WHERE s.recency_days >= ${primary_threshold}
                     AND s.account_recency_days < ${active_elsewhere_days})                     AS inactive_active_elsewhere,
    COUNT(DISTINCT s.customer_id) FILTER (WHERE s.recency_days >= ${primary_threshold})         AS accounts_with_inactive_category,
    COUNT(DISTINCT s.customer_id) FILTER (WHERE s.recency_days >= ${primary_threshold}
                     AND s.account_recency_days < ${active_elsewhere_days})                     AS accounts_inactive_category_active_elsewhere,
    COUNT(DISTINCT s.customer_id) FILTER (WHERE s.account_recency_days < ${active_elsewhere_days}) AS accounts_active_recently,
    -- Outcome columns stay NULL for scoring-only snapshots (outcomes not yet observable).
    CASE WHEN NOT w.is_scoring_only THEN AVG(o.returned_12m::INT) FILTER (WHERE s.recency_days >= ${primary_threshold}
                     AND s.account_recency_days < ${active_elsewhere_days}) END                 AS return_rate_active_elsewhere,
    CASE WHEN NOT w.is_scoring_only THEN AVG(o.returned_12m::INT) FILTER (WHERE s.recency_days >= ${primary_threshold}
                     AND s.account_recency_days >= ${active_elsewhere_days}) END                AS return_rate_not_active_elsewhere,
    CASE WHEN NOT w.is_scoring_only THEN
        COUNT(*) FILTER (WHERE s.recency_days >= ${primary_threshold} AND o.returned_12m) END   AS inactive_returned,
    CASE WHEN NOT w.is_scoring_only THEN
        COUNT(*) FILTER (WHERE s.recency_days >= ${primary_threshold} AND o.holiday_return) END AS inactive_holiday_returns
FROM snap.category_snapshot AS s
JOIN snap.snapshot_windows AS w USING (snapshot_date)
LEFT JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
GROUP BY s.snapshot_date, s.label_version, w.is_scoring_only;

-- ---------------------------------------------------------------------------
-- Rule 7: category thresholds calibrated on earlier snapshots (Youden's J for
-- predicting non-return), falling back to the department, then overall, then the
-- fixed rule when even the overall level has too little training data
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.calibrated_thresholds AS
WITH training AS (
    SELECT s.label_version, s.category, s.department, s.recency_days, NOT o.returned_12m AS nonreturn
    FROM snap.category_snapshot AS s
    JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
    WHERE s.snapshot_date IN ${calibration_snapshots}
),
grid (threshold_days) AS (
    VALUES ${thresholds}
),
levels AS (
    SELECT label_version, 'category' AS level, category AS group_key, recency_days, nonreturn FROM training
    UNION ALL
    SELECT label_version, 'department', department, recency_days, nonreturn FROM training WHERE department IS NOT NULL
    UNION ALL
    SELECT label_version, 'overall', 'all', recency_days, nonreturn FROM training
),
scored AS (
    SELECT
        l.label_version, l.level, l.group_key, g.threshold_days,
        COUNT(*) FILTER (WHERE l.nonreturn)                                       AS nonreturners,
        COUNT(*) FILTER (WHERE NOT l.nonreturn)                                   AS returners,
        COUNT(*) FILTER (WHERE l.nonreturn AND l.recency_days >= g.threshold_days)     AS true_flags,
        COUNT(*) FILTER (WHERE NOT l.nonreturn AND l.recency_days >= g.threshold_days) AS false_flags
    FROM levels AS l CROSS JOIN grid AS g
    GROUP BY 1, 2, 3, 4
),
best AS (
    SELECT *,
           true_flags / nonreturners - false_flags / returners                    AS youden_j,
           ROW_NUMBER() OVER (PARTITION BY label_version, level, group_key
                              ORDER BY true_flags / nonreturners - false_flags / returners DESC,
                                       ABS(threshold_days - ${primary_threshold}), threshold_days) AS choice
    FROM scored
    WHERE nonreturners >= ${calibration_min_per_class} AND returners >= ${calibration_min_per_class}
),
chosen AS (
    SELECT label_version, level, group_key, threshold_days, youden_j, nonreturners + returners AS training_relationships
    FROM best WHERE choice = 1
),
categories AS (
    SELECT DISTINCT e.label_version, e.category, c.department
    FROM snap.eligible_categories AS e
    LEFT JOIN core.dim_category AS c ON c.category = e.category
)
SELECT
    k.label_version, k.category,
    -- Last resort when even the overall level has too little training data: the fixed rule.
    COALESCE(c.threshold_days, d.threshold_days, o.threshold_days, ${primary_threshold})   AS threshold_days,
    CASE WHEN c.threshold_days IS NOT NULL THEN 'category'
         WHEN d.threshold_days IS NOT NULL THEN 'department'
         WHEN o.threshold_days IS NOT NULL THEN 'overall'
         ELSE 'fixed rule (too little training data)' END                                  AS basis,
    COALESCE(c.youden_j, d.youden_j, o.youden_j)                                            AS youden_j,
    COALESCE(c.training_relationships, d.training_relationships, o.training_relationships) AS training_relationships
FROM categories AS k
LEFT JOIN chosen AS c ON c.label_version = k.label_version AND c.level = 'category' AND c.group_key = k.category
LEFT JOIN chosen AS d ON d.label_version = k.label_version AND d.level = 'department' AND d.group_key = k.department
LEFT JOIN chosen AS o ON o.label_version = k.label_version AND o.level = 'overall';

-- ---------------------------------------------------------------------------
-- Overdue rules 1-7 at their own volume
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TEMP TABLE rule_inputs AS
SELECT
    s.snapshot_date, s.label_version, s.customer_id, s.category, s.recency_days,
    NOT o.returned_12m                                                     AS nonreturn,
    s.category_median_gap,
    s.category_p75_gap,
    COALESCE(s.personal_median_gap, s.category_median_gap)                 AS customer_rhythm,
    COALESCE(s.personal_median_gap_min4, s.category_median_gap)            AS customer_rhythm_min4,
    t.threshold_days                                                       AS calibrated_threshold
FROM snap.category_snapshot AS s
JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
LEFT JOIN mart.calibrated_thresholds AS t ON t.label_version = s.label_version AND t.category = s.category;

CREATE OR REPLACE TABLE mart.overdue_rules AS
WITH flags AS (
    SELECT snapshot_date, label_version, nonreturn, 1 AS rule_order, 100 AS rule_sort, 'Rule 1: fixed 90 days' AS rule,
           recency_days >= ${primary_threshold} AS flagged FROM rule_inputs
    UNION ALL
    SELECT r.snapshot_date, r.label_version, r.nonreturn, 2, 200 + t.threshold_days, 'Rule 2: fixed ' || t.threshold_days || ' days',
           r.recency_days >= t.threshold_days
    FROM rule_inputs AS r CROSS JOIN (VALUES ${thresholds}) AS t(threshold_days)
    WHERE t.threshold_days <> ${primary_threshold}
    UNION ALL
    SELECT snapshot_date, label_version, nonreturn, 3, 600, 'Rule 3: category median interval',
           recency_days >= category_median_gap FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, nonreturn, 4, 700, 'Rule 4: category 75th percentile interval',
           recency_days >= category_p75_gap FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, nonreturn, 6, 800, 'Rule 6: customer-specific rhythm (3+ purchase-days)',
           recency_days >= customer_rhythm FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, nonreturn, 6, 801, 'Rule 6 sensitivity: customer-specific rhythm (4+ purchase-days)',
           recency_days >= customer_rhythm_min4 FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, nonreturn, 7, 900, 'Rule 7: calibrated category thresholds',
           recency_days >= calibrated_threshold FROM rule_inputs
)
SELECT
    snapshot_date, label_version, rule_order, rule_sort, rule,
    snapshot_date IN ${calibration_snapshots} AND rule_order = 7                    AS is_in_sample,
    COUNT(*)                                                                        AS eligible,
    COUNT(*) FILTER (WHERE nonreturn)                                               AS nonreturners,
    COUNT(*) FILTER (WHERE flagged)                                                 AS flagged,
    COUNT(*) FILTER (WHERE flagged AND nonreturn)                                   AS flagged_nonreturned,
    CASE WHEN COUNT(*) FILTER (WHERE flagged) > 0 THEN
        COUNT(*) FILTER (WHERE flagged AND nonreturn) / COUNT(*) FILTER (WHERE flagged) END  AS precision,
    COUNT(*) FILTER (WHERE flagged AND nonreturn) / COUNT(*) FILTER (WHERE nonreturn)  AS recall,
    COUNT(*) FILTER (WHERE nonreturn) / COUNT(*)                                       AS prevalence
FROM flags
GROUP BY snapshot_date, label_version, rule_order, rule_sort, rule;

-- ---------------------------------------------------------------------------
-- Ranking rules at the 90-day rule's volume (expected precision across ties)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.overdue_rules_matched_volume AS
WITH volume AS (
    SELECT snapshot_date, label_version, COUNT(*) FILTER (WHERE recency_days >= ${primary_threshold}) AS volume
    FROM rule_inputs GROUP BY 1, 2
),
scores AS (
    SELECT snapshot_date, label_version, 1 AS rule_order, 'Rule 1: recency (fixed 90 days)' AS rule,
           CAST(recency_days AS DOUBLE) AS score, nonreturn FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, 4, 'Rule 4: recency / category 75th percentile interval',
           recency_days / category_p75_gap, nonreturn FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, 5, 'Rule 5: category-adjusted score (recency / category median interval)',
           recency_days / category_median_gap, nonreturn FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, 6, 'Rule 6: customer-specific overdue score (recency / own rhythm)',
           recency_days / customer_rhythm, nonreturn FROM rule_inputs
    UNION ALL
    SELECT snapshot_date, label_version, 7, 'Rule 7: recency / calibrated category threshold',
           recency_days / calibrated_threshold, nonreturn FROM rule_inputs
),
grouped AS (
    SELECT snapshot_date, label_version, rule_order, rule, score,
           COUNT(*) AS tied, COUNT(*) FILTER (WHERE nonreturn) AS tied_nonreturn
    FROM scores GROUP BY 1, 2, 3, 4, 5
),
cumulative AS (
    SELECT g.*, v.volume,
           SUM(tied) OVER w           AS cum_n,
           SUM(tied_nonreturn) OVER w AS cum_nonreturn
    FROM grouped AS g JOIN volume AS v USING (snapshot_date, label_version)
    WINDOW w AS (PARTITION BY g.snapshot_date, g.label_version, g.rule_order, g.rule ORDER BY g.score DESC
                 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
),
cut AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY snapshot_date, label_version, rule_order, rule ORDER BY cum_n) AS k
    FROM cumulative WHERE cum_n >= volume
)
SELECT
    snapshot_date, label_version, rule_order, rule, volume,
    snapshot_date IN ${calibration_snapshots} AND rule_order = 7                              AS is_in_sample,
    (cum_nonreturn - tied_nonreturn) + (volume - (cum_n - tied)) * tied_nonreturn / tied     AS expected_nonreturned,
    ((cum_nonreturn - tied_nonreturn) + (volume - (cum_n - tied)) * tied_nonreturn / tied) / volume AS expected_precision
FROM cut WHERE k = 1;

-- ---------------------------------------------------------------------------
-- Extended history (Section 14)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.extended_history AS
SELECT
    s.snapshot_date, s.label_version,
    CASE WHEN s.has_earlier_history THEN 'earlier category history' ELSE 'no earlier category history' END AS history_group,
    COUNT(*)                         AS relationships,
    AVG(o.returned_12m::INT)         AS return_rate_12m,
    AVG(o.returned_365d::INT)        AS return_rate_365d
FROM snap.category_snapshot AS s
JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
WHERE s.recency_days >= ${primary_threshold} AND s.purchase_days_12m = 1 AND s.earlier_purchase_days IS NOT NULL
GROUP BY 1, 2, 3;

CREATE OR REPLACE TABLE mart.extended_history_features AS
SELECT
    s.snapshot_date, s.label_version,
    COUNT(*)                                                                              AS inactive_relationships,
    AVG(s.has_earlier_history::INT)                                                       AS share_with_earlier_history,
    AVG(s.earlier_purchase_days) FILTER (WHERE s.has_earlier_history)                     AS mean_earlier_purchase_days,
    AVG(s.earlier_spending) FILTER (WHERE s.has_earlier_history)                          AS mean_earlier_spending,
    AVG((s.purchase_days_12m >= ${rhythm_min_purchase_days})::INT)                        AS share_rhythm_eligible_12m,
    AVG((s.purchase_days_22m >= ${rhythm_min_purchase_days})::INT)                        AS share_rhythm_eligible_22m,
    AVG((s.previous_purchase_years > 0)::INT)                                             AS share_with_previous_years,
    AVG(s.reactivated_in_rhythm_window::INT)                                              AS share_previously_reactivated,
    AVG(s.rhythm_active_months)                                                           AS mean_active_months_in_rhythm_window
FROM snap.category_snapshot AS s
WHERE s.recency_days >= ${primary_threshold}
GROUP BY 1, 2;

-- Effect of older missing categories: a relationship without earlier category
-- history may have had earlier purchases that lack a category.
CREATE OR REPLACE TABLE mart.missingness_sensitivity AS
WITH earlier_uncategorized AS (
    SELECT w.snapshot_date, d.customer_id, COUNT(*) AS uncategorized_days
    FROM snap.snapshot_windows AS w
    JOIN core.fact_customer_day AS d
        ON w.extended_start IS NOT NULL AND d.order_date >= w.extended_start AND d.order_date < w.history_start
       AND d.has_uncategorized
    GROUP BY 1, 2
),
base AS (
    SELECT s.snapshot_date, s.label_version, s.has_earlier_history, o.returned_12m,
           u.customer_id IS NOT NULL AS account_had_uncategorized_earlier
    FROM snap.category_snapshot AS s
    JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
    LEFT JOIN earlier_uncategorized AS u USING (snapshot_date, customer_id)
    WHERE s.recency_days >= ${primary_threshold} AND s.purchase_days_12m = 1 AND s.earlier_purchase_days IS NOT NULL
)
SELECT
    snapshot_date, label_version,
    (SELECT AVG((f.category IS NULL)::INT) FROM core.fact_purchases AS f JOIN snap.snapshot_windows AS w
       ON f.order_date >= w.extended_start AND f.order_date < w.history_start
     WHERE w.snapshot_date = base.snapshot_date)                                               AS earlier_window_missing_rate,
    COUNT(*) FILTER (WHERE NOT has_earlier_history)                                            AS without_history,
    AVG(account_had_uncategorized_earlier::INT) FILTER (WHERE NOT has_earlier_history)         AS share_without_history_possibly_hidden,
    AVG(returned_12m::INT) FILTER (WHERE has_earlier_history)                                  AS return_rate_with_history,
    AVG(returned_12m::INT) FILTER (WHERE NOT has_earlier_history)                              AS return_rate_without_history,
    COUNT(*) FILTER (WHERE NOT account_had_uncategorized_earlier)                              AS relationships_clean_accounts,
    AVG(returned_12m::INT) FILTER (WHERE has_earlier_history AND NOT account_had_uncategorized_earlier)     AS return_rate_with_history_clean,
    AVG(returned_12m::INT) FILTER (WHERE NOT has_earlier_history AND NOT account_had_uncategorized_earlier) AS return_rate_without_history_clean
FROM base
GROUP BY 1, 2;

-- ---------------------------------------------------------------------------
-- Same-product returns among inactive relationships that returned (Section 11)
-- ---------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart.same_product_returns AS
SELECT
    p.snapshot_date, p.label_version,
    COUNT(*)                                                                         AS returners,
    COUNT(*) FILTER (WHERE p.product_ids_complete)                                   AS returners_complete_ids,
    COUNT(*) FILTER (WHERE p.product_ids_complete AND p.exact_product_first_return)  AS exact_first_return,
    COUNT(*) FILTER (WHERE p.product_ids_complete AND p.exact_product_any)           AS exact_any,
    COUNT(*) FILTER (WHERE p.return_kind = 'identical products only')                AS identical_only,
    COUNT(*) FILTER (WHERE p.return_kind = 'mixed')                                  AS mixed,
    COUNT(*) FILTER (WHERE p.return_kind = 'different products only')                AS different_only,
    COUNT(*) FILTER (WHERE p.return_kind = 'identifiers unavailable')                AS identifiers_unavailable
FROM outcome.category_product_return AS p
JOIN snap.category_snapshot AS s USING (snapshot_date, label_version, customer_id, category)
WHERE s.recency_days >= ${primary_threshold}
GROUP BY 1, 2;
