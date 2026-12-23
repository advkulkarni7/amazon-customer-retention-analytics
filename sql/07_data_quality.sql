-- 07_data_quality.sql
-- Phase 2: reconciliation, flag counts and the investigations listed in spec
-- Section 6, as aggregate tables in the meta schema (one set of rows per run).
-- Nothing here is customer-level.
--
-- Parameters: run_id, analysis_source, source_status,
-- snapshot_windows (a VALUES list of snapshot date, window months, window
-- start and window end, generated from config.yaml).

-- ---------------------------------------------------------------------------
-- 1. Reconciliation and the analytical dataset
-- ---------------------------------------------------------------------------
DELETE FROM meta.dataset_summary WHERE run_id = '${run_id}';

INSERT INTO meta.dataset_summary
WITH survey_ids AS (
    SELECT DISTINCT customer_id FROM stg.survey WHERE customer_id IS NOT NULL
),
purchase_ids AS (
    SELECT DISTINCT customer_id FROM stg.purchases WHERE customer_id IS NOT NULL
)
SELECT
    '${run_id}',
    '${analysis_source}',
    '${source_status}',
    (SELECT COUNT(*) FROM stg.purchases),
    (SELECT COUNT(*) FROM stg.purchases WHERE record_status = 'quarantined'),
    (SELECT COUNT(*) FROM stg.purchases WHERE record_status = 'before_window'),
    (SELECT COUNT(*) FROM stg.purchases WHERE record_status = 'after_window'),
    v.valid_records,
    v.valid_participants,
    v.analysis_months,
    v.first_valid_date,
    v.last_valid_date,
    v.valid_spending,
    v.valid_units,
    v.named_categories,
    v.missing_category_records,
    v.customer_purchase_days,
    v.customer_category_purchase_days,
    v.customer_product_purchase_days,
    (SELECT COUNT(*) FROM stg.purchases_dedup),
    (SELECT SUM(purchase_value) FROM stg.purchases_dedup),
    (SELECT COUNT(*) FROM stg.survey),
    (SELECT COUNT(*) FROM survey_ids),
    (SELECT COUNT(*) FROM survey_ids WHERE customer_id NOT IN (SELECT customer_id FROM purchase_ids)),
    (SELECT COUNT(*) FROM stg.survey WHERE NOT has_valid_purchase),
    (SELECT COUNT(*) FROM purchase_ids WHERE customer_id NOT IN (SELECT customer_id FROM survey_ids))
FROM (
    SELECT
        COUNT(*)                                                         AS valid_records,
        COUNT(DISTINCT customer_id)                                      AS valid_participants,
        COUNT(DISTINCT DATE_TRUNC('month', order_date))                  AS analysis_months,
        MIN(order_date)                                                  AS first_valid_date,
        MAX(order_date)                                                  AS last_valid_date,
        SUM(purchase_value)                                              AS valid_spending,
        SUM(quantity)                                                    AS valid_units,
        COUNT(DISTINCT category)                                         AS named_categories,
        COUNT(*) FILTER (WHERE category IS NULL)                         AS missing_category_records,
        COUNT(DISTINCT (customer_id, order_date))                        AS customer_purchase_days,
        COUNT(DISTINCT (customer_id, category, order_date)) FILTER (WHERE category IS NOT NULL)
                                                                         AS customer_category_purchase_days,
        COUNT(DISTINCT (customer_id, product_id, order_date)) FILTER (WHERE product_id IS NOT NULL)
                                                                         AS customer_product_purchase_days
    FROM stg.purchases_valid
) AS v;

-- ---------------------------------------------------------------------------
-- 2. Flags and quarantine
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_flag_summary WHERE run_id = '${run_id}';

INSERT INTO meta.dq_flag_summary
SELECT '${run_id}', 'quarantined', quarantine_reason, COUNT(*), NULL, COUNT(DISTINCT customer_id)
FROM stg.purchases WHERE record_status = 'quarantined'
GROUP BY quarantine_reason;

INSERT INTO meta.dq_flag_summary
SELECT '${run_id}', flag, rule, COUNT(*), SUM(purchase_value), COUNT(DISTINCT customer_id)
FROM (
    SELECT 'repeated_row' AS flag, 'all copies' AS rule, * FROM stg.purchases_valid WHERE is_repeated_row
    UNION ALL
    SELECT 'repeated_row', 'extra copies (removed in the de-duplicated version)', *
    FROM stg.purchases_valid WHERE repeat_copy_number > 1
    UNION ALL
    SELECT 'gift_card_candidate', 'any rule', * FROM stg.purchases_valid WHERE is_gift_card_candidate
    UNION ALL
    SELECT 'gift_card_candidate', gift_card_rule, * FROM stg.purchases_valid WHERE is_gift_card_candidate
    UNION ALL
    SELECT 'extreme_quantity', 'quantity at or above the threshold', * FROM stg.purchases_valid WHERE is_extreme_quantity
    UNION ALL
    SELECT 'abnormal_price', 'any rule', * FROM stg.purchases_valid WHERE is_abnormal_price
    UNION ALL
    SELECT 'abnormal_price', abnormal_price_rule, * FROM stg.purchases_valid WHERE is_abnormal_price
    UNION ALL
    SELECT 'extreme_quantity_or_abnormal_price', 'excluded in the outlier sensitivity (A10)', *
    FROM stg.purchases_valid WHERE is_extreme_quantity OR is_abnormal_price
)
GROUP BY flag, rule;

-- ---------------------------------------------------------------------------
-- 3. Missing metadata by month (missing categories by month and year;
--    historical changes in metadata completeness)
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_missingness_by_month WHERE run_id = '${run_id}';

INSERT INTO meta.dq_missingness_by_month
SELECT
    '${run_id}',
    CAST(DATE_TRUNC('month', order_date) AS DATE),
    COUNT(*),
    COUNT(*) FILTER (WHERE category IS NULL),
    COUNT(*) FILTER (WHERE title IS NULL),
    COUNT(*) FILTER (WHERE product_id IS NULL),
    COUNT(*) FILTER (WHERE shipping_state IS NULL),
    COUNT(*) FILTER (WHERE category IS NULL AND title IS NULL),
    SUM(purchase_value),
    COALESCE(SUM(purchase_value) FILTER (WHERE category IS NULL), 0)
FROM stg.purchases_valid
GROUP BY 2;

-- ---------------------------------------------------------------------------
-- 4. Missing categories alongside missing titles and product IDs
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_missing_crosstab WHERE run_id = '${run_id}';

INSERT INTO meta.dq_missing_crosstab
SELECT
    '${run_id}',
    category IS NULL,
    title IS NULL,
    product_id IS NULL,
    COUNT(*),
    SUM(purchase_value)
FROM stg.purchases_valid
GROUP BY 2, 3, 4;

-- ---------------------------------------------------------------------------
-- 5. Product IDs with several categories; label consistency within shoppers
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_product_category_counts WHERE run_id = '${run_id}';

INSERT INTO meta.dq_product_category_counts
SELECT '${run_id}', categories_per_product, COUNT(*), SUM(records)
FROM (
    SELECT product_id, COUNT(DISTINCT category) AS categories_per_product, COUNT(*) AS records
    FROM stg.purchases_valid
    WHERE product_id IS NOT NULL AND category IS NOT NULL
    GROUP BY product_id
)
GROUP BY categories_per_product;

DELETE FROM meta.dq_metrics WHERE run_id = '${run_id}';

INSERT INTO meta.dq_metrics
WITH per_product AS (
    SELECT
        product_id,
        COUNT(DISTINCT category)                     AS named_categories,
        COUNT(*) FILTER (WHERE category IS NULL)     AS missing_category_records,
        COUNT(*) FILTER (WHERE category IS NOT NULL) AS named_category_records
    FROM stg.purchases_valid
    WHERE product_id IS NOT NULL
    GROUP BY product_id
),
per_shopper_product AS (
    SELECT
        customer_id,
        product_id,
        COUNT(DISTINCT category)  AS named_categories,
        COUNT(DISTINCT title)     AS titles
    FROM stg.purchases_valid
    WHERE product_id IS NOT NULL
    GROUP BY customer_id, product_id
    HAVING COUNT(*) > 1
)
SELECT '${run_id}', 'product_labels', metric, value
FROM (
    SELECT 'products_with_named_category' AS metric,
           CAST(COUNT(*) FILTER (WHERE named_categories >= 1) AS DOUBLE) AS value FROM per_product
    UNION ALL
    SELECT 'products_with_several_named_categories',
           COUNT(*) FILTER (WHERE named_categories > 1) FROM per_product
    UNION ALL
    SELECT 'products_with_named_and_missing_category',
           COUNT(*) FILTER (WHERE named_categories >= 1 AND missing_category_records > 0) FROM per_product
    UNION ALL
    SELECT 'missing_category_records_of_labelled_products',
           COALESCE(SUM(missing_category_records) FILTER (WHERE named_categories >= 1), 0) FROM per_product
    UNION ALL
    SELECT 'shopper_product_pairs_with_several_records', COUNT(*) FROM per_shopper_product
    UNION ALL
    SELECT 'shopper_product_pairs_with_several_named_categories',
           COUNT(*) FILTER (WHERE named_categories > 1) FROM per_shopper_product
    UNION ALL
    SELECT 'shopper_product_pairs_with_several_titles',
           COUNT(*) FILTER (WHERE titles > 1) FROM per_shopper_product
);

-- Value ranges of valid records.
INSERT INTO meta.dq_metrics
SELECT '${run_id}', 'values', metric, value
FROM (
    SELECT 'min_unit_price' AS metric, CAST(MIN(unit_price) AS DOUBLE) AS value FROM stg.purchases_valid
    UNION ALL SELECT 'max_unit_price', MAX(unit_price) FROM stg.purchases_valid
    UNION ALL SELECT 'min_quantity', MIN(quantity) FROM stg.purchases_valid
    UNION ALL SELECT 'max_quantity', MAX(quantity) FROM stg.purchases_valid
    UNION ALL SELECT 'records_with_quantity_above_1', COUNT(*) FILTER (WHERE quantity > 1) FROM stg.purchases_valid
    UNION ALL SELECT 'median_unit_price', MEDIAN(unit_price) FROM stg.purchases_valid
);

-- ---------------------------------------------------------------------------
-- 6. Category coverage changes by year
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_category_coverage_by_year WHERE run_id = '${run_id}';

INSERT INTO meta.dq_category_coverage_by_year
WITH category_span AS (
    SELECT category, YEAR(MIN(order_date)) AS first_year, YEAR(MAX(order_date)) AS last_year
    FROM stg.purchases_valid
    WHERE category IS NOT NULL
    GROUP BY category
),
by_year AS (
    SELECT
        YEAR(order_date)                                              AS order_year,
        COUNT(*)                                                      AS records,
        SUM(purchase_value)                                           AS spending,
        COUNT(*) FILTER (WHERE category IS NULL)                      AS uncategorized_records,
        COALESCE(SUM(purchase_value) FILTER (WHERE category IS NULL), 0) AS uncategorized_spending,
        COUNT(DISTINCT category)                                      AS named_categories
    FROM stg.purchases_valid
    GROUP BY 1
)
SELECT
    '${run_id}',
    y.order_year,
    y.records,
    y.spending,
    y.uncategorized_records,
    y.uncategorized_spending,
    y.named_categories,
    (SELECT COUNT(*) FROM category_span WHERE first_year = y.order_year),
    (SELECT COUNT(*) FROM category_span WHERE last_year = y.order_year)
FROM by_year AS y;

-- ---------------------------------------------------------------------------
-- 7. First observation: participants with no observed 2018 purchase
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_first_observed WHERE run_id = '${run_id}';

INSERT INTO meta.dq_first_observed
WITH participant AS (
    SELECT
        customer_id,
        MIN(order_date)                                  AS first_date,
        COUNT(DISTINCT order_date)                       AS purchase_days,
        COUNT(DISTINCT DATE_TRUNC('month', order_date))  AS active_months
    FROM stg.purchases_valid
    GROUP BY customer_id
)
SELECT
    '${run_id}',
    YEAR(p.first_date),
    COUNT(*),
    MEDIAN(p.purchase_days),
    MEDIAN(p.active_months),
    COUNT(*) FILTER (WHERE s.is_shared_account),
    COUNT(s.customer_id)
FROM participant AS p
LEFT JOIN stg.survey AS s USING (customer_id)
GROUP BY 2;

DELETE FROM meta.dq_first_observed_month WHERE run_id = '${run_id}';

INSERT INTO meta.dq_first_observed_month
SELECT '${run_id}', first_month, COUNT(*)
FROM (
    SELECT customer_id, CAST(DATE_TRUNC('month', MIN(order_date)) AS DATE) AS first_month
    FROM stg.purchases_valid
    GROUP BY customer_id
)
GROUP BY first_month;

-- ---------------------------------------------------------------------------
-- 8. Repeated source rows by group size
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_repeat_groups WHERE run_id = '${run_id}';

INSERT INTO meta.dq_repeat_groups
SELECT '${run_id}', repeat_group_size, COUNT(*) FILTER (WHERE repeat_copy_number = 1), COUNT(*)
FROM stg.purchases_valid
WHERE is_repeated_row
GROUP BY repeat_group_size;

-- ---------------------------------------------------------------------------
-- 9. Missing categories inside snapshot history windows (input to the
--    Phase 6 sensitivity check on older windows)
-- ---------------------------------------------------------------------------
DELETE FROM meta.dq_missing_by_snapshot_window WHERE run_id = '${run_id}';

INSERT INTO meta.dq_missing_by_snapshot_window
WITH windows (snapshot_date, window_months, window_start, window_end) AS (
    VALUES ${snapshot_windows}
)
SELECT
    '${run_id}',
    w.snapshot_date,
    w.window_months,
    w.window_start,
    w.window_end,
    COUNT(p.source_row),
    COUNT(p.source_row) FILTER (WHERE p.category IS NULL),
    SUM(p.purchase_value),
    COALESCE(SUM(p.purchase_value) FILTER (WHERE p.category IS NULL), 0),
    COUNT(DISTINCT p.customer_id),
    COUNT(DISTINCT p.customer_id) FILTER (WHERE p.category IS NULL)
FROM windows AS w
LEFT JOIN stg.purchases_valid AS p
    ON p.order_date BETWEEN w.window_start AND w.window_end
GROUP BY w.snapshot_date, w.window_months, w.window_start, w.window_end;
