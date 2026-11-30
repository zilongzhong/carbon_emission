-- Read-only access for Power BI. bi_reader sees the report views (mart) and the
-- model table and results (ml), nothing else. Re-run after every rebuild,
-- because the tables are recreated.
GRANT USAGE ON SCHEMA mart, ml TO bi_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA mart, ml TO bi_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA mart, ml GRANT SELECT ON TABLES TO bi_reader;
REVOKE ALL ON SCHEMA raw, staging, clean, meta FROM bi_reader;
