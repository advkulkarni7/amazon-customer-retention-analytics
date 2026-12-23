-- 09_category_panel.sql
-- Phase 3: retrospective longitudinal category panel (spec Section 8) for one
-- version of the category labels. Run twice: on the labels as delivered
-- (label_version 'source', the labels the specification's reference figures use) and on the analysis labels
-- with every gift-card candidate under the gift-card category ('analysis',
-- decision D-035).
--
-- A category is in the panel if it has at least min_shoppers_per_year distinct
-- shoppers in each of the panel years, and at least min_multi_year_shoppers
-- shoppers who bought it in two or more calendar years of the window.
--
-- Parameters: run_id, label_version, label_column, panel_years (SQL list),
-- panel_year_count, multi_year_years (SQL list), min_shoppers_per_year,
-- min_multi_year_shoppers.

CREATE TABLE IF NOT EXISTS core.category_panel (
    label_version          VARCHAR NOT NULL,   -- source or analysis
    category               VARCHAR NOT NULL,
    years_meeting_minimum  INTEGER NOT NULL,   -- panel years with enough shoppers
    multi_year_shoppers    BIGINT  NOT NULL,   -- shoppers buying in two or more years
    is_panel               BOOLEAN NOT NULL,
    PRIMARY KEY (label_version, category)
);

DELETE FROM core.category_panel WHERE label_version = '${label_version}';

INSERT INTO core.category_panel
WITH shopper_years AS (
    SELECT DISTINCT ${label_column} AS category, customer_id, YEAR(order_date) AS order_year
    FROM core.fact_purchases
    WHERE ${label_column} IS NOT NULL
),
year_test AS (
    SELECT category, COUNT(*) FILTER (WHERE shoppers >= ${min_shoppers_per_year}) AS years_meeting_minimum
    FROM (
        SELECT category, order_year, COUNT(*) AS shoppers
        FROM shopper_years
        WHERE order_year IN ${panel_years}
        GROUP BY category, order_year
    )
    GROUP BY category
),
multi_year AS (
    SELECT category, COUNT(*) FILTER (WHERE purchase_years >= 2) AS multi_year_shoppers
    FROM (
        SELECT category, customer_id, COUNT(*) AS purchase_years
        FROM shopper_years
        WHERE order_year IN ${multi_year_years}
        GROUP BY category, customer_id
    )
    GROUP BY category
),
categories AS (
    SELECT DISTINCT category FROM shopper_years
)
SELECT
    '${label_version}',
    c.category,
    COALESCE(y.years_meeting_minimum, 0),
    COALESCE(m.multi_year_shoppers, 0),
    COALESCE(y.years_meeting_minimum, 0) = ${panel_year_count}
        AND COALESCE(m.multi_year_shoppers, 0) >= ${min_multi_year_shoppers}
FROM categories AS c
LEFT JOIN year_test AS y USING (category)
LEFT JOIN multi_year AS m USING (category);

-- Panel totals for this label version.
DELETE FROM meta.panel_summary WHERE run_id = '${run_id}' AND label_version = '${label_version}';

INSERT INTO meta.panel_summary
SELECT
    '${run_id}',
    '${label_version}',
    (SELECT COUNT(*) FROM core.category_panel WHERE label_version = '${label_version}'),
    (SELECT COUNT(*) FROM core.category_panel WHERE label_version = '${label_version}' AND is_panel),
    COUNT(*) FILTER (WHERE p.is_panel),
    COALESCE(SUM(f.purchase_value) FILTER (WHERE p.is_panel), 0),
    COUNT(*),
    SUM(f.purchase_value)
FROM core.fact_purchases AS f
LEFT JOIN core.category_panel AS p
    ON p.label_version = '${label_version}' AND p.category = f.${label_column};
