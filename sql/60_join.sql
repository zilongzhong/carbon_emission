-- Link each AGC point to the field plot at the same location: the nearest plot
-- with the same burn year, within 30 m. AGC coordinates are Landsat pixel
-- centres, up to ~16 m from the plot itself; n_candidates shows how crowded it was.
-- Several AGC points can share a plot (repeated pixels of one plot); 75_features.sql
-- averages them.

DROP TABLE IF EXISTS clean.agc_plot_link CASCADE;
CREATE TABLE clean.agc_plot_link AS
SELECT a.agc_key,
       a.burn_year,
       m.plot_id,
       round(m.dist_m::numeric, 2) AS dist_m,
       m.n_candidates
FROM clean.agc_points a
CROSS JOIN LATERAL (
    SELECT p.plot_id,
           staging.haversine_m(a.latitude, a.longitude, p.latitude, p.longitude) AS dist_m,
           count(*) OVER () AS n_candidates
    FROM clean.plots p
    WHERE p.burn_year = a.burn_year
      AND staging.haversine_m(a.latitude, a.longitude, p.latitude, p.longitude) <= 30
    ORDER BY dist_m, p.plot_id
    LIMIT 1
) m;
ALTER TABLE clean.agc_plot_link ADD PRIMARY KEY (agc_key);

-- Join checks.
INSERT INTO clean.check_results
SELECT 'agc', a.file_line, a.agc_key, 'agc_unmatched', 'flag',
       format('no %s plot within 30 m of %s, %s', a.burn_year, round(a.latitude::numeric, 5), round(a.longitude::numeric, 5))
FROM clean.agc_points a
WHERE NOT EXISTS (SELECT 1 FROM clean.agc_plot_link l WHERE l.agc_key = a.agc_key);

INSERT INTO clean.check_results
SELECT 'agc', a.file_line, a.agc_key, 'agc_carbon_mismatch', 'flag',
       format('AGC file %s vs plot %s: %s', a.ag_c_combusted_agcfile, l.plot_id, p.ag_c_combusted)
FROM clean.agc_points a
JOIN clean.agc_plot_link l USING (agc_key)
JOIN clean.plots p USING (plot_id)
WHERE p.ag_c_combusted IS NOT NULL
  AND abs(a.ag_c_combusted_agcfile - p.ag_c_combusted) > 0.0015;
