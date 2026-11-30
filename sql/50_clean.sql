-- Clean tables: every staging row without a 'drop' result, with -9999 turned
-- into NULL. Flagged rows stay. Stop rule: if more than 20% of plot rows are
-- dropped, the run stops, because the file is probably broken.

DO $$
DECLARE
    n_plots   bigint := (SELECT count(*) FROM staging.plots);
    n_dropped bigint := (SELECT count(DISTINCT record_id) FROM clean.check_results
                         WHERE source = 'plots' AND severity = 'drop');
BEGIN
    IF n_dropped > 0.20 * n_plots THEN
        RAISE EXCEPTION 'Stop rule: % of % plot rows (% %%) would be dropped. Check the file.',
            n_dropped, n_plots, round(100.0 * n_dropped / n_plots, 1);
    END IF;
END $$;

DROP TABLE IF EXISTS clean.plots CASCADE;
CREATE TABLE clean.plots AS
SELECT file_line, plot_id, project_name, treatment, site, burn_name, burn_year, burn_year_text, ecoregion,
       latitude, longitude,
       staging.na(dob)            AS dob,
       staging.na(ag_c_prefire)   AS ag_c_prefire,
       staging.na(ag_c_combusted) AS ag_c_combusted,
       staging.na(bg_c_combusted) AS bg_c_combusted,
       staging.na(drought_code)   AS drought_code,
       staging.na(wind_speed)     AS wind_speed,
       staging.na(ffmc)           AS ffmc,
       staging.na(temperature)    AS temperature
FROM staging.plots s
WHERE NOT EXISTS (SELECT 1 FROM clean.check_results r
                  WHERE r.source = 'plots' AND r.severity = 'drop' AND r.file_line = s.file_line);
ALTER TABLE clean.plots ADD PRIMARY KEY (plot_id);

DROP TABLE IF EXISTS clean.agc_points CASCADE;
CREATE TABLE clean.agc_points AS
SELECT *
FROM staging.agc_points s
WHERE NOT EXISTS (SELECT 1 FROM clean.check_results r
                  WHERE r.source = 'agc' AND r.severity = 'drop' AND r.file_line = s.file_line);
ALTER TABLE clean.agc_points ADD PRIMARY KEY (agc_key);
