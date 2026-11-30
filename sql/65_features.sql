-- Model table: one row per field plot that is linked to an AGC point and has
-- the target. Runs before 70_mart.sql because a report view counts its rows.
--
-- Target      ag_c_combusted (plot file, g C m-2)
-- Predictors  SR_B2..SR_B7 and dNBR from the AGC file (averaged when several
--             AGC pixels link to one plot); drought_code, wind_speed, ffmc and
--             temperature from the plot file (fire-day weather at the plot).
-- Group       fire_id = burn year + burn name. All plots of a fire are held out together.
--
-- Leakage: nothing measured after the fire on the ground goes in. Burn depth,
-- residual organic layer, prefire_sol, the burned proportions, bg_c_combusted,
-- ag_c_prefire and the AGC file's own (misaligned) carbon columns are left out.

DROP TABLE IF EXISTS ml.features CASCADE;
CREATE TABLE ml.features AS
SELECT p.plot_id                                    AS plot_key,
       p.burn_year || '-' || coalesce(p.burn_name, p.site) AS fire_id,
       p.burn_year,
       p.project_name,
       p.latitude,
       p.longitude,
       avg(a.sr_b2) AS sr_b2, avg(a.sr_b3) AS sr_b3, avg(a.sr_b4) AS sr_b4,
       avg(a.sr_b5) AS sr_b5, avg(a.sr_b6) AS sr_b6, avg(a.sr_b7) AS sr_b7,
       avg(a.dnbr)                                  AS dnbr,
       p.drought_code,
       p.wind_speed,
       p.ffmc,
       p.temperature,
       count(*)                                     AS n_agc_points,
       p.ag_c_combusted                             AS target_ag_c_combusted
FROM clean.plots p
JOIN clean.agc_plot_link l USING (plot_id)
JOIN clean.agc_points a USING (agc_key)
WHERE p.ag_c_combusted IS NOT NULL
GROUP BY p.plot_id;
ALTER TABLE ml.features ADD PRIMARY KEY (plot_key);

-- Results written by ml/automl.py. Kept across pipeline runs (one row set per run_id).
-- The views below are dropped first so the tables can change shape, then recreated.
DROP VIEW IF EXISTS ml.v_model_results, ml.v_predictions, ml.v_fold_results,
                    ml.v_feature_importance, ml.v_latest_run CASCADE;

CREATE TABLE IF NOT EXISTS ml.runs (
    run_id       text PRIMARY KEY,
    run_at       timestamptz NOT NULL DEFAULT now(),
    budget_s     integer NOT NULL,
    n_plots      integer NOT NULL,
    n_fires      integer NOT NULL,
    n_folds      integer NOT NULL,
    features     text NOT NULL
);
CREATE TABLE IF NOT EXISTS ml.model_results (
    run_id         text REFERENCES ml.runs ON DELETE CASCADE,
    model          text,
    is_baseline    boolean NOT NULL,
    rmse           double precision,
    mae            double precision,
    beats_baseline boolean,
    best_config    text,
    PRIMARY KEY (run_id, model)
);
CREATE TABLE IF NOT EXISTS ml.predictions (
    run_id     text REFERENCES ml.runs ON DELETE CASCADE,
    model      text,
    plot_key   text,
    fire_id    text,
    fold       integer,
    actual     double precision,
    predicted  double precision,
    PRIMARY KEY (run_id, model, plot_key)
);
CREATE TABLE IF NOT EXISTS ml.fold_results (
    run_id     text REFERENCES ml.runs ON DELETE CASCADE,
    model      text,
    fold       integer,
    test_fires text,
    n_test     integer,
    rmse       double precision,
    mae        double precision,
    PRIMARY KEY (run_id, model, fold)
);CREATE TABLE IF NOT EXISTS ml.feature_importance (
    run_id     text REFERENCES ml.runs ON DELETE CASCADE,
    model      text,
    feature    text,
    importance double precision,     -- mean increase in RMSE when the feature is shuffled
    PRIMARY KEY (run_id, model, feature)
);

-- Latest run, for Power BI.
CREATE OR REPLACE VIEW ml.v_latest_run AS
SELECT * FROM ml.runs ORDER BY run_at DESC LIMIT 1;

CREATE OR REPLACE VIEW ml.v_model_results AS
SELECT m.*, r.run_at, r.budget_s, r.n_plots, r.n_fires, r.n_folds
FROM ml.model_results m JOIN ml.v_latest_run r USING (run_id);

CREATE OR REPLACE VIEW ml.v_predictions AS
SELECT p.*, f.burn_year::text AS burn_year, f.project_name
FROM ml.predictions p
JOIN ml.v_latest_run r USING (run_id)
JOIN ml.features f USING (plot_key);

CREATE OR REPLACE VIEW ml.v_fold_results AS
SELECT f.* FROM ml.fold_results f JOIN ml.v_latest_run r USING (run_id);

CREATE OR REPLACE VIEW ml.v_feature_importance AS
SELECT i.* FROM ml.feature_importance i JOIN ml.v_latest_run r USING (run_id);
