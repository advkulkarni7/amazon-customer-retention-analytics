-- 19_interval_robustness.sql
-- Phase 6: robustness of the category-interval ranking (decision D-045). The
-- official figure uses the specification's rule 5: recency divided by the
-- category's median gap (every gap ending on or before the snapshot; category,
-- else department, else overall). Seventeen alternative definitions of the
-- interval are scored the same way, at the 90-day rule's volume, with expected
-- precision across ties. Two of them use gaps after the snapshot (the whole
-- window) and are shown only to bound the range; they are not admissible.
-- Runs in the same connection as 17_snapshots.sql (uses its temporary table).
--
-- Parameters: evaluation_snapshot, primary_threshold, min_repeat_shoppers.

CREATE OR REPLACE TABLE mart.category_interval_robustness AS
WITH win AS (
    SELECT * FROM snap.snapshot_windows WHERE snapshot_date = DATE '${evaluation_snapshot}'
),
relationships AS (
    SELECT s.label_version, s.customer_id, s.category, s.recency_days, s.category_median_gap,
           NOT o.returned_12m AS nonreturn
    FROM snap.category_snapshot AS s
    JOIN outcome.category_outcome AS o USING (snapshot_date, label_version, customer_id, category)
    WHERE s.snapshot_date = DATE '${evaluation_snapshot}'
),
all_gaps AS (
    SELECT d.label_version, d.category, d.customer_id, d.order_date, d.previous_date,
           DATE_DIFF('day', d.previous_date, d.order_date) AS gap
    FROM snapshot_category_days AS d
    WHERE d.previous_date IS NOT NULL
),
gaps AS (
    SELECT g.*, w.history_start, w.extended_start
    FROM all_gaps AS g CROSS JOIN win AS w
    WHERE g.order_date <= w.snapshot_date
),
eligible_gaps AS (
    SELECT g.* FROM gaps AS g JOIN relationships AS r USING (label_version, customer_id, category)
),
per_shopper AS (
    SELECT label_version, category, customer_id,
           MEDIAN(gap)                                                AS all_median,
           MEDIAN(gap) FILTER (WHERE order_date >= history_start)     AS m12_median,
           MEDIAN(gap) FILTER (WHERE order_date >= extended_start)    AS m22_median
    FROM gaps GROUP BY 1, 2, 3
),
per_shopper_whole AS (
    SELECT label_version, category, customer_id, MEDIAN(gap) AS whole_median FROM all_gaps GROUP BY 1, 2, 3
),
overall AS (
    SELECT label_version, MEDIAN(gap) AS overall_median FROM gaps GROUP BY 1
),
intervals AS (
    SELECT label_version, category, 1 AS variant_order, MEDIAN(gap) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 2 AS variant_order, MEDIAN(gap) FILTER (WHERE order_date >= history_start) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 3 AS variant_order, MEDIAN(gap) FILTER (WHERE order_date >= extended_start) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 4 AS variant_order, MEDIAN(gap) FILTER (WHERE previous_date >= history_start) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 5 AS variant_order, MEDIAN(gap) FILTER (WHERE previous_date >= extended_start) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 6 AS variant_order, QUANTILE_DISC(gap, 0.5) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 7 AS variant_order, QUANTILE_CONT(gap, 0.75) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 8 AS variant_order, AVG(gap) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 9 AS variant_order, MEDIAN(all_median) AS interval_days
    FROM per_shopper GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 10 AS variant_order, MEDIAN(m12_median) AS interval_days
    FROM per_shopper GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 11 AS variant_order, MEDIAN(m22_median) AS interval_days
    FROM per_shopper GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 12 AS variant_order, MEDIAN(gap) AS interval_days
    FROM eligible_gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 13 AS variant_order, MEDIAN(gap) FILTER (WHERE order_date >= history_start) AS interval_days
    FROM eligible_gaps GROUP BY 1, 2
    UNION ALL
    SELECT g.label_version, g.category, 14 AS variant_order, CASE WHEN COUNT(DISTINCT g.customer_id) >= ${min_repeat_shoppers} THEN MEDIAN(g.gap) ELSE MAX(o.overall_median) END AS interval_days
    FROM gaps AS g JOIN overall AS o USING (label_version) GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 15 AS variant_order, MEDIAN(gap) AS interval_days
    FROM gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 16 AS variant_order, MEDIAN(gap) AS interval_days
    FROM all_gaps GROUP BY 1, 2
    UNION ALL
    SELECT label_version, category, 17 AS variant_order, MEDIAN(whole_median) AS interval_days
    FROM per_shopper_whole GROUP BY 1, 2
),
variant_list (variant_order, variant, uses_outcome_year) AS (
    VALUES
        (1, 'pooled median, all gaps before the snapshot', FALSE),
        (2, 'pooled median, gaps ending in the 12-month window', FALSE),
        (3, 'pooled median, gaps ending in the 22-month window', FALSE),
        (4, 'pooled median, both purchases in the 12-month window', FALSE),
        (5, 'pooled median, both purchases in the 22-month window', FALSE),
        (6, 'discrete median (an observed gap), all gaps', FALSE),
        (7, 'pooled 75th percentile, all gaps', FALSE),
        (8, 'pooled mean, all gaps', FALSE),
        (9, 'per-shopper median, all gaps', FALSE),
        (10, 'per-shopper median, gaps ending in the 12-month window', FALSE),
        (11, 'per-shopper median, gaps ending in the 22-month window', FALSE),
        (12, 'pooled median, gaps of eligible relationships only', FALSE),
        (13, 'pooled median, gaps of eligible relationships ending in the 12-month window', FALSE),
        (14, 'pooled median, category if >= 30 repeat shoppers, else overall', FALSE),
        (15, 'difference instead of ratio: recency minus pooled median', FALSE),
        (16, 'pooled median over the whole window (includes the outcome year)', TRUE),
        (17, 'per-shopper median over the whole window (includes the outcome year)', TRUE)
),
-- Every relationship is scored under every variant; a missing interval ranks last.
scored AS (
    SELECT r.label_version, v.variant_order, v.variant, v.uses_outcome_year, r.nonreturn,
           CASE WHEN v.variant_order = 15 THEN r.recency_days - i.interval_days
                ELSE r.recency_days / NULLIF(i.interval_days, 0) END AS score
    FROM relationships AS r
    CROSS JOIN variant_list AS v
    LEFT JOIN intervals AS i ON i.label_version = r.label_version AND i.category = r.category
                            AND i.variant_order = v.variant_order
    UNION ALL
    SELECT label_version, 0, 'official: specification rule 5 (pooled median; category, else department, else overall)',
           FALSE, nonreturn, recency_days / category_median_gap
    FROM relationships
),
volume AS (
    SELECT label_version, COUNT(*) FILTER (WHERE recency_days >= ${primary_threshold}) AS volume,
           COUNT(*) FILTER (WHERE recency_days >= ${primary_threshold} AND nonreturn) AS fixed_rule_nonreturned
    FROM relationships GROUP BY 1
),
grouped AS (
    SELECT label_version, variant_order, variant, uses_outcome_year, score,
           COUNT(*) AS tied, COUNT(*) FILTER (WHERE nonreturn) AS tied_nonreturn
    FROM scored GROUP BY 1, 2, 3, 4, 5
),
cumulative AS (
    SELECT g.*, v.volume, v.fixed_rule_nonreturned,
           SUM(tied) OVER w AS cum_n, SUM(tied_nonreturn) OVER w AS cum_nonreturn
    FROM grouped AS g JOIN volume AS v USING (label_version)
    WINDOW w AS (PARTITION BY g.label_version, g.variant_order ORDER BY g.score DESC NULLS LAST
                 ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
),
cut AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY label_version, variant_order ORDER BY cum_n) AS k
    FROM cumulative WHERE cum_n >= volume
)
SELECT
    label_version, variant_order, variant, uses_outcome_year, volume,
    (cum_nonreturn - tied_nonreturn) + (volume - (cum_n - tied)) * tied_nonreturn / tied           AS expected_nonreturned,
    ((cum_nonreturn - tied_nonreturn) + (volume - (cum_n - tied)) * tied_nonreturn / tied) / volume AS expected_precision,
    fixed_rule_nonreturned,
    fixed_rule_nonreturned / volume                                                                AS fixed_rule_precision
FROM cut WHERE k = 1
ORDER BY label_version, variant_order;
