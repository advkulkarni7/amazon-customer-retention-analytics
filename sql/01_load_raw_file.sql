-- 01_load_raw_file.sql
-- Loads one source CSV into the raw layer exactly as delivered: every column as
-- text, plus source_row, the record's position in the file (1 = first data row).
-- The pipeline checks source_row against the file itself after loading.
-- The CSV sniffer reads the whole file (sample_size = -1), so rare rows near the
-- end cannot change the detected layout.
-- Parameters: ${table}, ${path}.

CREATE OR REPLACE TABLE raw.${table} AS
SELECT
    ROW_NUMBER() OVER () AS source_row,
    *
FROM read_csv('${path}', all_varchar = true, header = true, sample_size = -1);
