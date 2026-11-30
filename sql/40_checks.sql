-- Data checks. Every problem found becomes one row in clean.check_results.
--   drop : the row is removed in 50_clean.sql
--   flag : the row is kept; the problem is reported (and handled downstream)
-- 60_join.sql adds the join checks (unmatched points, carbon mismatch).

DROP TABLE IF EXISTS clean.check_results CASCADE;
CREATE TABLE clean.check_results (
    source      text NOT NULL,      -- 'plots' or 'agc'
    file_line   bigint,             -- line in the CSV (header = 1)
    record_id   text NOT NULL,      -- plot_id or agc_key
    check_name  text NOT NULL,
    severity    text NOT NULL CHECK (severity IN ('drop', 'flag')),
    detail      text
);

-- What each check means; reports read the explanation from here.
DROP TABLE IF EXISTS clean.check_catalog CASCADE;
CREATE TABLE clean.check_catalog (
    source text, check_name text, severity text, explanation text,
    PRIMARY KEY (source, check_name)
);
INSERT INTO clean.check_catalog VALUES
 ('plots', 'duplicate_plot_id',      'drop', 'project_id seen before.'),
 ('plots', 'invalid_coordinates',    'drop', 'Location missing or outside 40-75 N, 180-50 W.'),
 ('plots', 'burn_year_after_2016',   'drop', 'Dataset ends in 2016, so a later year is a typo.'),
 ('plots', 'control_plot',           'flag', 'Unburned control plot; kept for maps only.'),
 ('plots', 'target_missing',         'flag', 'ag_c_combusted is -9999; not used by the models.'),
 ('plots', 'bg_c_missing',           'flag', 'bg_c_combusted is -9999.'),
 ('plots', 'predictor_missing',      'flag', 'A weather predictor is -9999; models fill it in.'),
 ('plots', 'agc_exceeds_prefire',    'flag', 'More carbon burned than existed: impossible.'),
 ('agc',   'invalid_coordinates',    'drop', 'Location missing or outside the study region.'),
 ('agc',   'duplicate_agc_row',      'drop', 'Repeated export of the same pixel.'),
 ('agc',   'negative_reflectance',   'flag', 'Reflectance below 0 (a known Landsat artefact).'),
 ('agc',   'agc_unmatched',          'flag', 'No field plot within 30 m.'),
 ('agc',   'agc_carbon_mismatch',    'flag', 'Its carbon belongs to another plot; plot-file carbon is used.');

-- ---------------------------------------------------------------- plots --
INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'duplicate_plot_id', 'drop', 'first seen on line ' || first_line
FROM (SELECT *, min(file_line) OVER (PARTITION BY plot_id) AS first_line FROM staging.plots) p
WHERE file_line > first_line;

INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'invalid_coordinates', 'drop',
       format('lat %s, lon %s', latitude, longitude)
FROM staging.plots
WHERE latitude IS NULL OR longitude IS NULL
   OR latitude NOT BETWEEN 40 AND 75 OR longitude NOT BETWEEN -180 AND -50;

INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'burn_year_after_2016', 'drop', 'burn_year ' || burn_year
FROM staging.plots
WHERE burn_year > 2016;

INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'control_plot', 'flag', 'burn_year ' || burn_year_text
FROM staging.plots
WHERE burn_year IS NULL;

INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'target_missing', 'flag', 'ag_c_combusted ' || coalesce(ag_c_combusted::text, 'empty')
FROM staging.plots
WHERE burn_year IS NOT NULL AND staging.na(ag_c_combusted) IS NULL;

INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'bg_c_missing', 'flag', 'bg_c_combusted ' || coalesce(bg_c_combusted::text, 'empty')
FROM staging.plots
WHERE burn_year IS NOT NULL AND staging.na(bg_c_combusted) IS NULL;

INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'predictor_missing', 'flag',
       concat_ws(', ',
           CASE WHEN staging.na(drought_code) IS NULL THEN 'drought_code' END,
           CASE WHEN staging.na(ffmc)         IS NULL THEN 'ffmc' END,
           CASE WHEN staging.na(wind_speed)   IS NULL THEN 'wind_speed' END,
           CASE WHEN staging.na(temperature)  IS NULL THEN 'temperature' END)
FROM staging.plots
WHERE burn_year IS NOT NULL
  AND (staging.na(drought_code) IS NULL OR staging.na(ffmc) IS NULL
       OR staging.na(wind_speed) IS NULL OR staging.na(temperature) IS NULL);

INSERT INTO clean.check_results
SELECT 'plots', file_line, plot_id, 'agc_exceeds_prefire', 'flag',
       format('combusted %s > prefire %s', ag_c_combusted, ag_c_prefire)
FROM staging.plots
WHERE staging.na(ag_c_combusted) > staging.na(ag_c_prefire);

-- ------------------------------------------------------------------ agc --
INSERT INTO clean.check_results
SELECT 'agc', file_line, agc_key, 'invalid_coordinates', 'drop',
       format('lat %s, lon %s', latitude, longitude)
FROM staging.agc_points
WHERE latitude IS NULL OR longitude IS NULL
   OR latitude NOT BETWEEN 40 AND 75 OR longitude NOT BETWEEN -180 AND -50;

INSERT INTO clean.check_results
SELECT 'agc', file_line, agc_key, 'duplicate_agc_row', 'drop', 'same as line ' || first_line
FROM (SELECT *, min(file_line) OVER (
          PARTITION BY burn_year, latitude, longitude, sr_b2, sr_b3, sr_b4, sr_b5, sr_b6, sr_b7, dnbr
      ) AS first_line
      FROM staging.agc_points) a
WHERE file_line > first_line;

INSERT INTO clean.check_results
SELECT 'agc', file_line, agc_key, 'negative_reflectance', 'flag',
       concat_ws(', ',
           CASE WHEN sr_b2 < 0 THEN 'SR_B2 ' || round(sr_b2::numeric, 4) END,
           CASE WHEN sr_b3 < 0 THEN 'SR_B3 ' || round(sr_b3::numeric, 4) END,
           CASE WHEN sr_b4 < 0 THEN 'SR_B4 ' || round(sr_b4::numeric, 4) END,
           CASE WHEN sr_b5 < 0 THEN 'SR_B5 ' || round(sr_b5::numeric, 4) END,
           CASE WHEN sr_b6 < 0 THEN 'SR_B6 ' || round(sr_b6::numeric, 4) END,
           CASE WHEN sr_b7 < 0 THEN 'SR_B7 ' || round(sr_b7::numeric, 4) END)
FROM staging.agc_points
WHERE least(sr_b2, sr_b3, sr_b4, sr_b5, sr_b6, sr_b7) < 0;
