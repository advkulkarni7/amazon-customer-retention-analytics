-- 04_compare_copies.sql
-- Compares the Harvard and Kaggle copies of one file as multisets of complete
-- rows. A row is matched only if every compared column is identical (NULLs
-- count as equal), and a repeated row must appear equally often in both copies.
-- Rows left over on either side are kept in meta for investigation; they stay
-- in the local database and are never exported.
-- Parameters: ${logical_name}, ${table_a} (Harvard), ${table_b} (Kaggle),
-- ${columns} (the quoted column names present in both copies).

CREATE OR REPLACE TABLE meta.diff_${logical_name}_only_in_harvard AS
SELECT ${columns} FROM raw.${table_a}
EXCEPT ALL
SELECT ${columns} FROM raw.${table_b};

CREATE OR REPLACE TABLE meta.diff_${logical_name}_only_in_kaggle AS
SELECT ${columns} FROM raw.${table_b}
EXCEPT ALL
SELECT ${columns} FROM raw.${table_a};
