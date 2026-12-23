-- 11_category_eligibility.sql
-- Phase 3: point-in-time category eligibility (spec Sections 8 and 12). A
-- category is eligible at a reference date if at least min_shoppers distinct
-- accounts bought it in the window_months calendar months ending on that date.
-- Only purchases on or before the reference date are read, so eligibility never
-- uses future information. Reference dates must be month-ends.
--
-- Usage: SELECT * FROM core.eligible_categories(DATE '2021-10-31', 12, 100);
--
-- Parameters: snapshot_dates (VALUES list of reference dates), window_months,
-- min_shoppers.

CREATE OR REPLACE MACRO core.eligible_categories(ref_date, window_months, min_shoppers) AS TABLE
    SELECT category, COUNT(DISTINCT customer_id) AS shoppers
    FROM core.fact_customer_category_day
    WHERE order_date >  CAST(ref_date - to_months(window_months) AS DATE)
      AND order_date <= ref_date
    GROUP BY category
    HAVING COUNT(DISTINCT customer_id) >= min_shoppers;

-- Materialized for every snapshot in config.yaml (primary and September). Same
-- rule as the macro, written as a join; a test checks that both agree.
CREATE OR REPLACE TABLE core.category_eligibility AS
SELECT
    s.snapshot_date,
    ${window_months}                   AS window_months,
    d.category,
    COUNT(DISTINCT d.customer_id)      AS shoppers
FROM (VALUES ${snapshot_dates}) AS s(snapshot_date)
JOIN core.fact_customer_category_day AS d
    ON  d.order_date >  CAST(s.snapshot_date - to_months(${window_months}) AS DATE)
    AND d.order_date <= s.snapshot_date
GROUP BY s.snapshot_date, d.category
HAVING COUNT(DISTINCT d.customer_id) >= ${min_shoppers}
ORDER BY s.snapshot_date, d.category;
