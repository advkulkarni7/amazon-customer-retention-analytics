-- 06_stage_survey.sql
-- Phase 2: survey staging table with the key and the seven approved survey
-- fields only (decision D-022, amendment A8). Every other survey column stays
-- in the raw layer and never reaches later layers; the reason for each
-- exclusion is in the utilization matrix. These fields are for description and
-- the model audit only, never model features.
--
-- Parameters: survey_table, survey_columns (generated from
-- survey.column_names in config.yaml), single_user_label.

CREATE OR REPLACE TABLE stg.survey AS
WITH approved AS (
    SELECT
        NULLIF(TRIM("Survey ResponseID"), '')  AS customer_id,
        ${survey_columns}
    FROM raw.${survey_table}
),

purchase_presence AS (
    SELECT
        customer_id,
        TRUE                                    AS has_any_purchase_record,
        BOOL_OR(record_status = 'valid')        AS has_valid_purchase
    FROM stg.purchases
    WHERE customer_id IS NOT NULL
    GROUP BY customer_id
)

SELECT
    a.*,
    -- Shared account: more than one person uses it (NULL if unanswered).
    CASE WHEN a.account_sharing IS NULL THEN NULL
         ELSE a.account_sharing <> '${single_user_label}' END    AS is_shared_account,
    COALESCE(p.has_any_purchase_record, FALSE)                    AS has_any_purchase_record,
    COALESCE(p.has_valid_purchase, FALSE)                         AS has_valid_purchase
FROM approved AS a
LEFT JOIN purchase_presence AS p USING (customer_id)
ORDER BY a.customer_id;
