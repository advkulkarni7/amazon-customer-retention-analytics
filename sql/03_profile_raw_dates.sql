-- 03_profile_raw_dates.sql
-- Date coverage of a raw purchase file, for the investigation of records
-- outside the analysis window (decision D-003):
--   1. records and participants by order month;
--   2. participants by the month of their last record. Data collection ran from
--      November 2022 to 2023-03-20, so most histories should end in that span.
-- Parameters: ${run_id}, ${source}, ${table}.

DELETE FROM meta.raw_records_by_month
WHERE run_id = '${run_id}' AND source = '${source}';

INSERT INTO meta.raw_records_by_month
SELECT
    '${run_id}'                                                     AS run_id,
    '${source}'                                                     AS source,
    CAST(DATE_TRUNC('month', TRY_CAST("Order Date" AS DATE)) AS DATE) AS order_month,
    COUNT(*)                                                        AS records,
    COUNT(DISTINCT "Survey ResponseID")                             AS participants
FROM raw.${table}
GROUP BY order_month;

DELETE FROM meta.raw_participant_last_month
WHERE run_id = '${run_id}' AND source = '${source}';

INSERT INTO meta.raw_participant_last_month
WITH last_record AS (
    SELECT
        "Survey ResponseID"                    AS customer_id,
        MAX(TRY_CAST("Order Date" AS DATE))    AS last_order_date
    FROM raw.${table}
    GROUP BY "Survey ResponseID"
)
SELECT
    '${run_id}'                                             AS run_id,
    '${source}'                                             AS source,
    CAST(DATE_TRUNC('month', last_order_date) AS DATE)      AS last_order_month,
    COUNT(*)                                                AS participants
FROM last_record
GROUP BY last_order_month;
