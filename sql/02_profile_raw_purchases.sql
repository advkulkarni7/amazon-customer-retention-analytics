-- 02_profile_raw_purchases.sql
-- One-row profile of a raw purchase file, used for the Phase 1 benchmark check
-- and the Harvard/Kaggle comparison. Values are parsed leniently (TRY_CAST);
-- values that fail to parse are counted, never silently dropped.
-- Purchase value = unit price x quantity in exact decimal arithmetic.
-- Parameters: ${run_id}, ${source}, ${table}, ${analysis_start}, ${analysis_end},
-- ${collection_end}.

DELETE FROM meta.raw_purchase_profile
WHERE run_id = '${run_id}' AND source = '${source}';

INSERT INTO meta.raw_purchase_profile
WITH parsed AS (
    SELECT
        "Survey ResponseID"                                     AS customer_id,
        TRY_CAST("Order Date" AS DATE)                          AS order_date,
        TRY_CAST("Purchase Price Per Unit" AS DECIMAL(18, 6))   AS unit_price,
        TRY_CAST("Quantity" AS DECIMAL(18, 6))                  AS quantity,
        NULLIF(TRIM("Category"), '')                            AS category,
        "Purchase Price Per Unit"                               AS unit_price_text,
        "Quantity"                                              AS quantity_text
    FROM raw.${table}
)
SELECT
    '${run_id}'                                                                 AS run_id,
    '${source}'                                                                 AS source,
    COUNT(*)                                                                    AS records,
    COUNT(DISTINCT customer_id)                                                 AS participants,
    COUNT(DISTINCT category)                                                    AS named_categories,
    SUM(unit_price * quantity)                                                  AS purchase_value,
    SUM(quantity)                                                               AS units,
    COUNT(*) FILTER (WHERE order_date IS NULL)                                  AS unparseable_dates,
    COUNT(*) FILTER (WHERE unit_price IS NULL AND unit_price_text IS NOT NULL)  AS unparseable_prices,
    COUNT(*) FILTER (WHERE quantity IS NULL AND quantity_text IS NOT NULL)      AS unparseable_quantities,
    MIN(order_date)                                                             AS min_order_date,
    MAX(order_date)                                                             AS max_order_date,
    COUNT(*) FILTER (WHERE order_date < DATE '${analysis_start}')               AS records_before_window,
    COUNT(*) FILTER (WHERE order_date > DATE '${analysis_end}')                 AS records_after_window,
    COUNT(DISTINCT customer_id) FILTER (WHERE order_date > DATE '${analysis_end}')   AS participants_after_window,
    COUNT(*) FILTER (WHERE order_date > DATE '${collection_end}')               AS records_after_collection_end,
    COUNT(DISTINCT customer_id) FILTER (WHERE order_date > DATE '${collection_end}') AS participants_after_collection_end
FROM parsed;
