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
