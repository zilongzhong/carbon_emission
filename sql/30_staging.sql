-- Typed copies. Text that is not a number becomes NULL; -9999 is kept here so
-- the checks in 40_checks.sql can see it and report it.

CREATE OR REPLACE FUNCTION staging.to_num(t text) RETURNS double precision
LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
    RETURN nullif(trim(t), '')::double precision;
EXCEPTION WHEN others THEN
    RETURN NULL;
END $$;

-- -9999 is the plot file's missing-value code.
CREATE OR REPLACE FUNCTION staging.na(x double precision) RETURNS double precision
LANGUAGE sql IMMUTABLE AS $$ SELECT CASE WHEN x = -9999 THEN NULL ELSE x END $$;

-- Great-circle distance in metres between two lat/lon points.
CREATE OR REPLACE FUNCTION staging.haversine_m(lat1 float8, lon1 float8, lat2 float8, lon2 float8)
RETURNS float8 LANGUAGE sql IMMUTABLE AS $$
    SELECT 2 * 6371000 * asin(sqrt(
        sin(radians(lat2 - lat1) / 2) ^ 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ^ 2))
$$;

DROP TABLE IF EXISTS staging.plots CASCADE;
CREATE TABLE staging.plots AS
SELECT row_no + 1                                   AS file_line,
       project_id                                   AS plot_id,
       project_name,
       CASE WHEN treatment = 'burn' THEN 'burned' ELSE lower(treatment) END AS treatment,
       site,
       nullif(burn_name, 'NA')                      AS burn_name,
       burn_year                                    AS burn_year_text,  -- also 'Control' / 'unburned'
       CASE WHEN burn_year ~ '^\d{4}$' THEN burn_year::int END AS burn_year,
       ecoregion_name_l2                            AS ecoregion,
       staging.to_num(latitude)                     AS latitude,
       staging.to_num(longitude)                    AS longitude,
       staging.to_num(dob)                          AS dob,
       staging.to_num(ag_c_prefire)                 AS ag_c_prefire,
       staging.to_num(ag_c_combusted)               AS ag_c_combusted,
       staging.to_num(bg_c_combusted)               AS bg_c_combusted,
       staging.to_num(drought_code)                 AS drought_code,
       staging.to_num(wind_speed)                   AS wind_speed,
       staging.to_num(fine_fuel_moisture_code)      AS ffmc,
       staging.to_num(temperature)                  AS temperature
FROM raw.plots;

DROP TABLE IF EXISTS staging.agc_points CASCADE;
CREATE TABLE staging.agc_points AS
SELECT row_no + 1                                   AS file_line,
       staging.to_num(burn_year)::int || '-' || regexp_replace("system:index", '_\d+$', '') AS agc_key,
       "system:index"                               AS system_index,
       staging.to_num(burn_year)::int               AS burn_year,
       staging.to_num(lat)                          AS latitude,
       staging.to_num(lon)                          AS longitude,
       staging.to_num(sr_b2) AS sr_b2, staging.to_num(sr_b3) AS sr_b3, staging.to_num(sr_b4) AS sr_b4,
       staging.to_num(sr_b5) AS sr_b5, staging.to_num(sr_b6) AS sr_b6, staging.to_num(sr_b7) AS sr_b7,
       staging.to_num(dnbr)                         AS dnbr,
       staging.to_num(fire_weather_index)           AS fwi_agcfile,
       staging.to_num(drought_code)                 AS drought_code_agcfile,
       staging.to_num(ag_c_combusted)               AS ag_c_combusted_agcfile,
       staging.to_num(bg_c_combusted)               AS bg_c_combusted_agcfile
FROM raw.agc_points;
