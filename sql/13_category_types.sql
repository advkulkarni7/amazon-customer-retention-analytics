-- 13_category_types.sql
-- Phase 3: assign one category type to every named category (analysis labels),
-- in the fixed order of amendment A1: holiday-seasonal, then replenishable,
-- then infrequent, then other (type names: decision D-039). Measures come from core.category_type_metrics (data up
-- to data_end only); cut-offs come from config.yaml.
--
--   holiday-seasonal  holiday_index_panel_adjusted >= holiday_seasonal_min_index
--   replenishable  repeat_share >= replenishable_min_repeat_share
--                  AND gap <= replenishable_max_gap_days
--                  AND same_product_share >= replenishable_min_same_product_share
--   infrequent     gap > infrequent_min_gap_days OR repeat_share <= infrequent_max_repeat_share
--   other          everything else, categories in always_other, and categories
--                  with too little history by data_end
--
-- Parameters: gap_column, holiday_seasonal_min_index, replenishable_min_repeat_share,
-- replenishable_max_gap_days, replenishable_min_same_product_share,
-- infrequent_min_gap_days, infrequent_max_repeat_share, always_other (SQL list),
-- min_shoppers, data_end.

CREATE OR REPLACE TABLE core.category_types AS
WITH assigned AS (
    SELECT
        category,
        CASE
            WHEN category IN ${always_other} THEN 'other'
            WHEN holiday_index_panel_adjusted >= ${holiday_seasonal_min_index} THEN 'holiday-seasonal'
            WHEN repeat_share >= ${replenishable_min_repeat_share}
             AND ${gap_column} <= ${replenishable_max_gap_days}
             AND same_product_share >= ${replenishable_min_same_product_share} THEN 'replenishable'
            WHEN ${gap_column} > ${infrequent_min_gap_days}
              OR repeat_share <= ${infrequent_max_repeat_share} THEN 'infrequent'
            ELSE 'other'
        END AS category_type,
        CASE
            WHEN category IN ${always_other} THEN 'fixed as other in config (not merchandise)'
            WHEN holiday_index_panel_adjusted >= ${holiday_seasonal_min_index} THEN 'holiday index rule'
            WHEN repeat_share >= ${replenishable_min_repeat_share}
             AND ${gap_column} <= ${replenishable_max_gap_days}
             AND same_product_share >= ${replenishable_min_same_product_share} THEN 'repeat, gap and same-product rule'
            WHEN ${gap_column} > ${infrequent_min_gap_days} THEN 'long gap rule'
            WHEN repeat_share <= ${infrequent_max_repeat_share} THEN 'low repeat share rule'
            ELSE 'no rule met'
        END AS type_basis
    FROM core.category_type_metrics
)
SELECT category, category_type, type_basis FROM assigned
UNION ALL
SELECT DISTINCT
    category,
    'other',
    'fewer than ${min_shoppers} shoppers by ${data_end}'
FROM core.fact_customer_category_day
WHERE category NOT IN (SELECT category FROM core.category_type_metrics)
ORDER BY category;
