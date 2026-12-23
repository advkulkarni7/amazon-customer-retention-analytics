-- 00_create_schemas.sql
-- Creates the layered schemas of the analytical database and the pipeline run log.
-- Runs at the start of every pipeline run; safe to repeat.
--
-- Data flows raw -> stg -> core -> snap / outcome -> model -> mart.
-- snap and outcome are separate on purpose: snapshot features may only use
-- information on or before the reference date, outcomes only information after it.

CREATE SCHEMA IF NOT EXISTS raw;      -- source files exactly as delivered
CREATE SCHEMA IF NOT EXISTS stg;      -- typed, flagged staging tables
CREATE SCHEMA IF NOT EXISTS core;     -- dimensions and purchase-day facts
CREATE SCHEMA IF NOT EXISTS snap;     -- snapshot features (history only)
CREATE SCHEMA IF NOT EXISTS outcome;  -- snapshot outcomes (future only)
CREATE SCHEMA IF NOT EXISTS model;    -- predictions, evaluations and forecasts
CREATE SCHEMA IF NOT EXISTS mart;     -- aggregated, suppression-checked reporting tables
CREATE SCHEMA IF NOT EXISTS meta;     -- pipeline run log and source register

CREATE TABLE IF NOT EXISTS meta.pipeline_runs (
    run_id         VARCHAR   PRIMARY KEY,
    started_at     TIMESTAMP NOT NULL,           -- UTC
    finished_at    TIMESTAMP,                    -- UTC
    mode           VARCHAR   NOT NULL CHECK (mode IN ('real', 'fixtures')),
    status         VARCHAR   NOT NULL CHECK (status IN ('running', 'succeeded', 'failed')),
    stages_run     VARCHAR,                      -- comma-separated stage names
    config_sha256  VARCHAR   NOT NULL            -- fingerprint of config.yaml
);

-- Which copy fed the run, so every result can be traced to it (decision D-031).
ALTER TABLE meta.pipeline_runs ADD COLUMN IF NOT EXISTS analysis_source VARCHAR;   -- harvard or kaggle
ALTER TABLE meta.pipeline_runs ADD COLUMN IF NOT EXISTS source_status   VARCHAR;   -- canonical or provisional

-- Source register: one row per source file per run (Phase 1).
CREATE TABLE IF NOT EXISTS meta.source_files (
    run_id           VARCHAR   NOT NULL,
    source           VARCHAR   NOT NULL,         -- harvard, kaggle or fred
    logical_name     VARCHAR   NOT NULL,         -- purchases, survey, fields, state_density, cpi
    file_name        VARCHAR   NOT NULL,
    relative_path    VARCHAR   NOT NULL,
    acquisition      VARCHAR   NOT NULL,         -- how the file was obtained
    origin           VARCHAR   NOT NULL,         -- where it came from
    size_bytes       BIGINT    NOT NULL,
    modified_at_utc  TIMESTAMP NOT NULL,         -- file timestamp (proxy for download time)
    sha256           VARCHAR   NOT NULL,
    md5              VARCHAR   NOT NULL,         -- Dataverse publishes MD5 checksums
    has_bom          BOOLEAN   NOT NULL,
    n_columns        INTEGER   NOT NULL,
    columns          VARCHAR   NOT NULL,         -- JSON list of header names
    data_rows        BIGINT    NOT NULL,
    PRIMARY KEY (run_id, source, logical_name)
);

-- Raw purchase-file profile: one row per source per run (Phase 1).
CREATE TABLE IF NOT EXISTS meta.raw_purchase_profile (
    run_id                             VARCHAR NOT NULL,
    source                             VARCHAR NOT NULL,
    records                            BIGINT,
    participants                       BIGINT,
    named_categories                   BIGINT,
    purchase_value                     DECIMAL(38, 6),
    units                              DECIMAL(38, 6),
    unparseable_dates                  BIGINT,
    unparseable_prices                 BIGINT,
    unparseable_quantities             BIGINT,
    min_order_date                     DATE,
    max_order_date                     DATE,
    records_before_window              BIGINT,
    records_after_window               BIGINT,
    participants_after_window          BIGINT,
    records_after_collection_end       BIGINT,
    participants_after_collection_end  BIGINT,
    PRIMARY KEY (run_id, source)
);

-- Raw records and participants by order month (Phase 1 date investigation).
CREATE TABLE IF NOT EXISTS meta.raw_records_by_month (
    run_id        VARCHAR NOT NULL,
    source        VARCHAR NOT NULL,
    order_month   DATE,                          -- NULL for unparseable dates
    records       BIGINT  NOT NULL,
    participants  BIGINT  NOT NULL
);

-- Participants by the month of their last raw record (Phase 1 date investigation).
CREATE TABLE IF NOT EXISTS meta.raw_participant_last_month (
    run_id            VARCHAR NOT NULL,
    source            VARCHAR NOT NULL,
    last_order_month  DATE,
    participants      BIGINT  NOT NULL
);

-- Harvard vs Kaggle comparison: one row per compared file per run (Phase 1).
CREATE TABLE IF NOT EXISTS meta.source_comparison (
    run_id                   VARCHAR NOT NULL,
    logical_name             VARCHAR NOT NULL,
    rows_harvard             BIGINT  NOT NULL,
    rows_kaggle              BIGINT  NOT NULL,
    rows_only_in_harvard     BIGINT  NOT NULL,
    rows_only_in_kaggle      BIGINT  NOT NULL,
    columns_compared         INTEGER NOT NULL,
    columns_only_in_harvard  VARCHAR NOT NULL,   -- JSON list
    columns_only_in_kaggle   VARCHAR NOT NULL,   -- JSON list
    identical_bytes          BOOLEAN NOT NULL,
    PRIMARY KEY (run_id, logical_name)
);

-- ---------------------------------------------------------------------------
-- Phase 2 data quality tables: aggregates only, one set of rows per run.
-- ---------------------------------------------------------------------------

-- Raw-to-analysis reconciliation and the analytical dataset in one row.
CREATE TABLE IF NOT EXISTS meta.dataset_summary (
    run_id                           VARCHAR NOT NULL PRIMARY KEY,
    analysis_source                  VARCHAR NOT NULL,   -- harvard or kaggle (D-031)
    source_status                    VARCHAR NOT NULL,   -- canonical or provisional
    raw_records                      BIGINT,
    quarantined_records              BIGINT,
    records_before_window            BIGINT,
    records_after_window             BIGINT,
    valid_records                    BIGINT,
    valid_participants               BIGINT,
    analysis_months                  BIGINT,             -- months with at least one valid record
    first_valid_date                 DATE,
    last_valid_date                  DATE,
    valid_spending                   DECIMAL(38, 2),
    valid_units                      BIGINT,
    named_categories                 BIGINT,
    missing_category_records         BIGINT,
    customer_purchase_days           BIGINT,
    customer_category_purchase_days  BIGINT,             -- named categories only
    customer_product_purchase_days   BIGINT,             -- known product IDs only
    dedup_records                    BIGINT,
    dedup_spending                   DECIMAL(38, 2),
    survey_rows                      BIGINT,
    survey_participants              BIGINT,
    survey_without_any_purchase      BIGINT,
    survey_without_valid_purchase    BIGINT,
    purchasers_without_survey        BIGINT
);

-- Records, spending and participants per flag and rule (valid records; quarantine on all records).
CREATE TABLE IF NOT EXISTS meta.dq_flag_summary (
    run_id        VARCHAR NOT NULL,
    flag          VARCHAR NOT NULL,
    rule          VARCHAR NOT NULL,
    records       BIGINT,
    spending      DECIMAL(38, 2),
    participants  BIGINT
);

-- Metadata completeness of valid records by order month.
CREATE TABLE IF NOT EXISTS meta.dq_missingness_by_month (
    run_id                      VARCHAR NOT NULL,
    order_month                 DATE    NOT NULL,
    records                     BIGINT,
    missing_category            BIGINT,
    missing_title               BIGINT,
    missing_product_id          BIGINT,
    missing_shipping_state      BIGINT,
    missing_category_and_title  BIGINT,
    spending                    DECIMAL(38, 2),
    missing_category_spending   DECIMAL(38, 2)
);

-- Missing categories alongside missing titles and product IDs (valid records).
CREATE TABLE IF NOT EXISTS meta.dq_missing_crosstab (
    run_id              VARCHAR NOT NULL,
    category_missing    BOOLEAN,
    title_missing       BOOLEAN,
    product_id_missing  BOOLEAN,
    records             BIGINT,
    spending            DECIMAL(38, 2)
);

-- Products by the number of distinct named categories they carry (valid records).
CREATE TABLE IF NOT EXISTS meta.dq_product_category_counts (
    run_id                  VARCHAR NOT NULL,
    categories_per_product  BIGINT,
    products                BIGINT,
    records                 BIGINT
);

-- Named-category coverage by calendar year (valid records).
CREATE TABLE IF NOT EXISTS meta.dq_category_coverage_by_year (
    run_id                     VARCHAR NOT NULL,
    order_year                 INTEGER,
    records                    BIGINT,
    spending                   DECIMAL(38, 2),
    uncategorized_records      BIGINT,
    uncategorized_spending     DECIMAL(38, 2),
    named_categories           BIGINT,   -- categories with at least one record that year
    first_seen_categories      BIGINT,   -- categories whose first record falls in that year
    last_seen_categories       BIGINT    -- categories whose last record falls in that year
);

-- Participants by the year and month of their first valid record.
CREATE TABLE IF NOT EXISTS meta.dq_first_observed (
    run_id                  VARCHAR NOT NULL,
    first_observed_year     INTEGER,
    participants            BIGINT,
    median_purchase_days    DOUBLE,
    median_active_months    DOUBLE,
    shared_accounts         BIGINT,
    survey_answered         BIGINT
);
CREATE TABLE IF NOT EXISTS meta.dq_first_observed_month (
    run_id                VARCHAR NOT NULL,
    first_observed_month  DATE,
    participants          BIGINT
);

-- Groups of identical source rows by group size (valid records).
CREATE TABLE IF NOT EXISTS meta.dq_repeat_groups (
    run_id      VARCHAR NOT NULL,
    group_size  BIGINT,
    groups      BIGINT,
    records     BIGINT
);

-- Missing categories inside the history windows used by snapshot features.
CREATE TABLE IF NOT EXISTS meta.dq_missing_by_snapshot_window (
    run_id                              VARCHAR NOT NULL,
    snapshot_date                       DATE,
    window_months                       INTEGER,
    window_start                        DATE,
    window_end                          DATE,
    records                             BIGINT,
    missing_category_records            BIGINT,
    spending                            DECIMAL(38, 2),
    missing_category_spending           DECIMAL(38, 2),
    participants                        BIGINT,
    participants_with_missing_category  BIGINT
);

-- Scalar results of the investigations: (section, metric) -> value.
CREATE TABLE IF NOT EXISTS meta.dq_metrics (
    run_id   VARCHAR NOT NULL,
    section  VARCHAR NOT NULL,
    metric   VARCHAR NOT NULL,
    value    DOUBLE
);

-- Missing values per source column (empty text counts as missing).
CREATE TABLE IF NOT EXISTS meta.column_missingness (
    run_id       VARCHAR NOT NULL,
    dataset      VARCHAR NOT NULL,
    column_name  VARCHAR NOT NULL,
    rows         BIGINT,
    missing      BIGINT
);

-- Automated Phase 2 checks: every check must pass for the stage to succeed.
CREATE TABLE IF NOT EXISTS meta.dq_checks (
    run_id      VARCHAR NOT NULL,
    check_name  VARCHAR NOT NULL,
    passed      BOOLEAN NOT NULL,
    detail      VARCHAR
);

-- ---------------------------------------------------------------------------
-- Phase 3 summary tables: aggregates only, one set of rows per run.
-- ---------------------------------------------------------------------------

-- Category panel totals per label version (source labels and analysis labels, D-035).
CREATE TABLE IF NOT EXISTS meta.panel_summary (
    run_id             VARCHAR NOT NULL,
    label_version      VARCHAR NOT NULL,
    named_categories   BIGINT,
    panel_categories   BIGINT,
    panel_records      BIGINT,
    panel_spending     DECIMAL(38, 2),
    total_records      BIGINT,           -- all valid records, uncategorized included
    total_spending     DECIMAL(38, 2),
    PRIMARY KEY (run_id, label_version)
);

-- Gift-card candidates moved to the gift-card category, by their delivered label (D-035).
CREATE TABLE IF NOT EXISTS meta.gift_card_relabel (
    run_id                        VARCHAR NOT NULL,
    source_category               VARCHAR NOT NULL,
    source_is_gift_card_category  BOOLEAN,   -- consolidation of gift-card labels vs a mislabelled gift card
    records                       BIGINT,
    spending                      DECIMAL(38, 2),
    shoppers                      BIGINT,
    source_category_records       BIGINT,    -- all records with this delivered label
    panel_on_source_labels        BOOLEAN,
    panel_on_analysis_labels      BOOLEAN,
    holiday_index_source_labels   DOUBLE,    -- raw holiday index, seasons in config
    holiday_index_analysis_labels DOUBLE
);

-- Automated Phase 3 checks: every check must pass for the stage to succeed.
CREATE TABLE IF NOT EXISTS meta.core_checks (
    run_id      VARCHAR NOT NULL,
    check_name  VARCHAR NOT NULL,
    passed      BOOLEAN NOT NULL,
    detail      VARCHAR
);

-- Automated checks of the analysis phases (Phase 4 onward): every check must pass.
CREATE TABLE IF NOT EXISTS meta.analysis_checks (
    run_id      VARCHAR NOT NULL,
    phase       INTEGER NOT NULL,
    check_name  VARCHAR NOT NULL,
    passed      BOOLEAN NOT NULL,
    detail      VARCHAR
);
