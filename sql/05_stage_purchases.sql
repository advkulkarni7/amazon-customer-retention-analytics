-- 05_stage_purchases.sql
-- Phase 2: typed, flagged staging table of every raw purchase record from the
-- analysis source (decision D-031). Nothing is dropped and nothing is changed
-- in the raw layer: each record gets a status and a set of flags.
--
-- record_status
--   quarantined    the record cannot be used (reason in quarantine_reason)
--   before_window  dated before the analysis window
--   after_window   dated after the analysis window
--   valid          usable and inside the analysis window
--
-- Purchase value = unit price x quantity, in exact decimal arithmetic (cents).
-- Flags never remove records (spec Section 6). The "all valid records" version
-- is stg.purchases_valid; the de-duplicated sensitivity version keeps the first
-- copy of each group of identical source rows (stg.purchases_dedup).
--
-- Parameters: purchases_table, survey_table, analysis_start,
-- analysis_end, max_price_decimals, gift_card_categories,
-- gift_card_title_pattern, gift_card_title_exclusion_pattern,
-- extreme_quantity_min, abnormal_price_factor,
-- abnormal_price_min_product_records.

CREATE OR REPLACE TABLE stg.purchases AS
WITH typed AS (
    SELECT
        source_row,
        NULLIF(TRIM("Survey ResponseID"), '')                                    AS customer_id,
        TRY_CAST(NULLIF(TRIM("Order Date"), '') AS DATE)                         AS order_date,
        TRY_CAST(NULLIF(TRIM("Purchase Price Per Unit"), '') AS DECIMAL(18, 6))  AS price_exact,
        TRY_CAST(NULLIF(TRIM("Quantity"), '') AS DECIMAL(18, 6))                 AS quantity_exact,
        UPPER(NULLIF(TRIM("Shipping Address State"), ''))                        AS shipping_state,
        NULLIF(TRIM("Title"), '')                                                AS title,
        NULLIF(TRIM("ASIN/ISBN (Product Code)"), '')                             AS product_id,
        NULLIF(TRIM("Category"), '')                                             AS category,
        -- Repeated source rows: identical text in all eight source columns.
        COUNT(*) OVER identical_rows                                             AS repeat_group_size,
        ROW_NUMBER() OVER (identical_rows ORDER BY source_row)                   AS repeat_copy_number
    FROM raw.${purchases_table}
    WINDOW identical_rows AS (
        PARTITION BY "Order Date", "Purchase Price Per Unit", "Quantity", "Shipping Address State",
                     "Title", "ASIN/ISBN (Product Code)", "Category", "Survey ResponseID"
    )
),

checked AS (
    SELECT
        *,
        CASE
            WHEN customer_id IS NULL                                  THEN 'missing customer ID'
            WHEN order_date IS NULL                                   THEN 'missing or unparseable order date'
            WHEN price_exact IS NULL                                  THEN 'missing or unparseable unit price'
            WHEN quantity_exact IS NULL                               THEN 'missing or unparseable quantity'
            WHEN price_exact < 0                                      THEN 'negative unit price'
            WHEN price_exact <> ROUND(price_exact, ${max_price_decimals}) THEN 'unit price finer than cents'
            WHEN quantity_exact <= 0                                  THEN 'quantity not positive'
            WHEN quantity_exact <> FLOOR(quantity_exact)              THEN 'fractional quantity'
        END AS quarantine_reason
    FROM typed
),

valued AS (
    SELECT
        source_row,
        customer_id,
        order_date,
        CASE WHEN quarantine_reason IS NULL THEN CAST(price_exact AS DECIMAL(18, 2)) END  AS unit_price,
        CASE WHEN quarantine_reason IS NULL THEN CAST(quantity_exact AS INTEGER) END      AS quantity,
        shipping_state,
        title,
        product_id,
        category,
        CASE
            WHEN quarantine_reason IS NOT NULL                THEN 'quarantined'
            WHEN order_date < DATE '${analysis_start}'        THEN 'before_window'
            WHEN order_date > DATE '${analysis_end}'          THEN 'after_window'
            ELSE 'valid'
        END                                                                               AS record_status,
        quarantine_reason,
        repeat_group_size,
        repeat_copy_number
    FROM checked
),

gift_cards AS (
    SELECT
        *,
        CAST(unit_price * quantity AS DECIMAL(18, 2))                                    AS purchase_value,
        COALESCE(category IN ${gift_card_categories}, FALSE)                             AS gift_card_by_category,
        COALESCE(
            regexp_matches(LOWER(title), '${gift_card_title_pattern}')
            AND NOT regexp_matches(LOWER(title), '${gift_card_title_exclusion_pattern}'),
            FALSE
        )                                                                                 AS gift_card_by_title
    FROM valued
),

-- Typical price of each product: median unit price over its valid records,
-- gift cards excluded (their denominations vary by design).
product_prices AS (
    SELECT
        product_id,
        MEDIAN(unit_price)  AS median_unit_price,
        COUNT(*)            AS valid_records
    FROM gift_cards
    WHERE record_status = 'valid'
      AND product_id IS NOT NULL
      AND NOT (gift_card_by_category OR gift_card_by_title)
    GROUP BY product_id
    HAVING COUNT(*) >= ${abnormal_price_min_product_records}
),

flagged AS (
SELECT
    g.source_row,
    g.customer_id,
    g.order_date,
    g.unit_price,
    g.quantity,
    g.purchase_value,
    g.shipping_state,
    g.title,
    g.product_id,
    g.category,
    g.record_status,
    g.quarantine_reason,
    g.repeat_group_size,
    g.repeat_copy_number,
    g.repeat_group_size > 1                                            AS is_repeated_row,
    g.gift_card_by_category OR g.gift_card_by_title                    AS is_gift_card_candidate,
    CASE
        WHEN g.gift_card_by_category AND g.gift_card_by_title THEN 'category and title'
        WHEN g.gift_card_by_category                          THEN 'category only'
        WHEN g.gift_card_by_title                             THEN 'title only'
    END                                                                AS gift_card_rule,
    COALESCE(g.quantity >= ${extreme_quantity_min}, FALSE)             AS is_extreme_quantity,
    CASE
        WHEN g.unit_price = 0                                                      THEN 'zero price'
        WHEN g.unit_price >= ${abnormal_price_factor} * p.median_unit_price        THEN 'high vs product median'
        WHEN g.unit_price <= p.median_unit_price / ${abnormal_price_factor}        THEN 'low vs product median'
    END                                                                AS abnormal_price_rule,
    p.median_unit_price                                                AS product_median_unit_price,
    g.customer_id IN (SELECT NULLIF(TRIM("Survey ResponseID"), '') FROM raw.${survey_table})
                                                                       AS has_survey_response
FROM gift_cards AS g
LEFT JOIN product_prices AS p
    ON  g.product_id = p.product_id
    AND NOT (g.gift_card_by_category OR g.gift_card_by_title)
)

SELECT *, abnormal_price_rule IS NOT NULL AS is_abnormal_price
FROM flagged
ORDER BY source_row;

-- The analysis version: every valid record in the window, flags kept.
CREATE OR REPLACE VIEW stg.purchases_valid AS
SELECT * FROM stg.purchases WHERE record_status = 'valid';

-- Sensitivity version: the first copy of each group of identical source rows.
CREATE OR REPLACE VIEW stg.purchases_dedup AS
SELECT * FROM stg.purchases WHERE record_status = 'valid' AND repeat_copy_number = 1;

-- Records that cannot be used, with the reason. Their raw text stays in the raw layer.
CREATE OR REPLACE VIEW stg.purchases_quarantine AS
SELECT source_row, customer_id, order_date, quarantine_reason
FROM stg.purchases WHERE record_status = 'quarantined';
