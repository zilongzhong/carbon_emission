CREATE SCHEMA IF NOT EXISTS raw;      -- files as loaded, every column as text
CREATE SCHEMA IF NOT EXISTS staging;  -- typed copies with safe conversions
CREATE SCHEMA IF NOT EXISTS clean;    -- rows that passed the checks, plus the reject table
CREATE SCHEMA IF NOT EXISTS mart;     -- views for Power BI
CREATE SCHEMA IF NOT EXISTS meta;     -- where each file came from
CREATE SCHEMA IF NOT EXISTS ml;       -- features and model results