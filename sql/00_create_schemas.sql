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
