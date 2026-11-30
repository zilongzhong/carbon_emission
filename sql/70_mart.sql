-- Report views. bi_reader can read mart and ml, not raw/staging/clean.

-- ------------------------------------------------------------ checks ------
CREATE OR REPLACE VIEW mart.v_reject_summary AS
SELECT r.source,
       r.severity,
       r.check_name,
       count(*)                                        AS n_rows,
       round(100.0 * count(*) / CASE r.source WHEN 'plots' THEN (SELECT count(*) FROM staging.plots)
                                              ELSE (SELECT count(*) FROM staging.agc_points) END, 1)
                                                       AS pct_of_source,
       c.explanation
FROM clean.check_results r
LEFT JOIN clean.check_catalog c USING (source, check_name)
GROUP BY r.source, r.severity, r.check_name, c.explanation;

CREATE OR REPLACE VIEW mart.v_reject_detail AS
SELECT source, file_line, record_id, check_name, severity, detail
FROM clean.check_results;

-- Row counts through the pipeline, per source.
CREATE OR REPLACE VIEW mart.v_row_flow AS
SELECT 'plots' AS source, 1 AS step_order, 'rows in file' AS step, count(*) AS n FROM staging.plots
UNION ALL SELECT 'plots', 2, 'after drop checks', count(*) FROM clean.plots
UNION ALL SELECT 'plots', 3, 'linked to an AGC point', count(DISTINCT plot_id) FROM clean.agc_plot_link
UNION ALL SELECT 'plots', 4, 'in the model table', count(*) FROM ml.features
UNION ALL SELECT 'agc', 1, 'rows in file', count(*) FROM staging.agc_points
UNION ALL SELECT 'agc', 2, 'after drop checks', count(*) FROM clean.agc_points
UNION ALL SELECT 'agc', 3, 'linked to a plot', count(*) FROM clean.agc_plot_link;

-- ------------------------------------------------------------- plots ------
CREATE OR REPLACE VIEW mart.v_plots AS
SELECT p.*,
       p.burn_year || '-' || coalesce(p.burn_name, p.site) AS fire_id,
       EXISTS (SELECT 1 FROM clean.agc_plot_link l WHERE l.plot_id = p.plot_id) AS agc_matched,
       p.burn_year IN (2014, 2015)                         AS in_agc_years
FROM clean.plots p;

-- Linked plots with both carbon values, for the CarbonPlots report.
CREATE OR REPLACE VIEW mart.field_plots AS
SELECT p.plot_id, p.project_name, p.site, p.burn_year::text AS burn_year, p.ecoregion,
       p.latitude, p.longitude, p.dob, p.ag_c_combusted, p.bg_c_combusted,
       l.n_agc_rows, l.dist_m,
       CASE WHEN p.ag_c_combusted < 100  THEN '0-100'
            WHEN p.ag_c_combusted < 300  THEN '100-300'
            WHEN p.ag_c_combusted < 600  THEN '300-600'
            ELSE '600+' END            AS ag_class,
       CASE WHEN p.bg_c_combusted < 1000 THEN '0-1000'
            WHEN p.bg_c_combusted < 2500 THEN '1000-2500'
            WHEN p.bg_c_combusted < 4000 THEN '2500-4000'
            ELSE '4000+' END           AS bg_class
FROM clean.plots p
JOIN (SELECT plot_id, count(*) AS n_agc_rows, min(dist_m) AS dist_m
      FROM clean.agc_plot_link GROUP BY plot_id) l USING (plot_id)
WHERE p.ag_c_combusted IS NOT NULL AND p.bg_c_combusted IS NOT NULL;

CREATE OR REPLACE VIEW mart.carbon_long AS
SELECT plot_id, burn_year, v.variable, v.value
FROM mart.field_plots
CROSS JOIN LATERAL (VALUES
    ('ag_c_combusted', ag_c_combusted),
    ('bg_c_combusted', bg_c_combusted)
) v(variable, value);

CREATE OR REPLACE VIEW mart.carbon_stats AS
SELECT burn_year,
       variable,
       count(*)                                              AS n,
       round(avg(value)::numeric, 1)                         AS mean,
       round(stddev_samp(value)::numeric, 1)                 AS sd,
       round(min(value)::numeric, 1)                         AS min,
       round(percentile_cont(0.25) WITHIN GROUP (ORDER BY value)::numeric, 1) AS p25,
       round(percentile_cont(0.50) WITHIN GROUP (ORDER BY value)::numeric, 1) AS median,
       round(percentile_cont(0.75) WITHIN GROUP (ORDER BY value)::numeric, 1) AS p75,
       round(max(value)::numeric, 1)                         AS max
FROM mart.carbon_long
GROUP BY burn_year, variable;

CREATE OR REPLACE VIEW mart.pipeline_counts AS
SELECT y.burn_year::text                                                           AS burn_year,
       (SELECT count(*) FROM staging.agc_points a WHERE a.burn_year = y.burn_year) AS agc_rows,
       (SELECT count(*) FROM clean.agc_plot_link l WHERE l.burn_year = y.burn_year) AS agc_rows_linked,
       (SELECT count(DISTINCT plot_id) FROM clean.agc_plot_link l WHERE l.burn_year = y.burn_year) AS linked_plots,
       (SELECT count(DISTINCT plot_id) FROM clean.agc_plot_link l WHERE l.burn_year = y.burn_year)
       - (SELECT count(*) FROM mart.field_plots f WHERE f.burn_year = y.burn_year::text) AS plots_rejected,
       (SELECT count(*) FROM mart.field_plots f WHERE f.burn_year = y.burn_year::text) AS plots_valid
FROM (VALUES (2014), (2015)) y(burn_year);
