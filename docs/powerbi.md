# Power BI

The report is a Power BI project: `powerbi\FireCarbon.pbip`. It reads the
PostgreSQL views in `mart` and `ml`. Its two pages are:

1. **Data checks:** rows dropped and flagged per check, rows through the pipeline,
   and what each check means.
2. **Model results:** held-out RMSE and MAE for each model against the mean baseline,
   predicted vs measured values, permutation importance, and which fires were held
   out in each fold.

`tools\build_powerbi_ml.py` generates the project. Rebuild it after changing the
script rather than editing the JSON by hand.

## Before you open it

```powershell
.\run.ps1                    # database: checks, clean tables, ml.features, views
python ml\automl.py          # model results in ml.*
```

## Connect

1. Open `powerbi\FireCarbon.pbip` and click **Refresh**.
2. When Power BI asks for credentials for `localhost;firecarbon`, choose
   **Database**, then enter user `bi_reader` and its password (stored in
   `%APPDATA%\postgresql\pgpass.conf`).
3. The connection uses **Import** mode. Server and database are the parameters
   `PgServer` (`localhost`) and `PgDatabase` (`firecarbon`), under
   *Transform data → Edit parameters*.
4. If Power BI asks to connect without encryption, accept. The server is
   local.

If you already saved credentials as another user, change them:
*File → Options and settings → Data source settings → localhost;firecarbon →
Edit Permissions → Credentials → Edit*.

`bi_reader` can read `mart` and `ml` only. This command must be refused:

```powershell
psql -U bi_reader -c "select count(*) from clean.plots;"   # ERROR: permission denied for schema clean
```

## Tables

| Power BI table | View | Contents |
|---|---|---|
| RejectSummary | `mart.v_reject_summary` | one row per check: source, severity, rows, % of file, explanation |
| RejectDetail | `mart.v_reject_detail` | every problem with its CSV line number |
| RowFlow | `mart.v_row_flow` | row counts at each pipeline step |
| ModelResults | `ml.v_model_results` | latest run: RMSE, MAE, beats_baseline per model |
| Predictions | `ml.v_predictions` | held-out prediction per plot and model |
| FoldResults | `ml.v_fold_results` | per-fold RMSE and MAE, with the held-out fires |
| Importance | `ml.v_feature_importance` | permutation importance per model and predictor |

Relationships: `Predictions[model]`, `FoldResults[model]` and
`Importance[model]` each point to `ModelResults[model]`, many-to-one. The
model slicer on page 2 filters all of them.

## Measures

These 14 measures are already in the project. To build the report by hand,
paste each one in with *Modeling → New measure*, into the table named before
the colon.

```dax
RejectSummary: Rows dropped =
    CALCULATE ( SUM ( RejectSummary[n_rows] ), RejectSummary[severity] = "drop" )

RejectSummary: Rows flagged =
    CALCULATE ( SUM ( RejectSummary[n_rows] ), RejectSummary[severity] = "flag" )

RejectSummary: Plot drop rate =
    DIVIDE (
        COALESCE ( CALCULATE ( SUM ( RejectSummary[n_rows] ),
                               RejectSummary[severity] = "drop", RejectSummary[source] = "plots" ), 0 ),
        [Plot rows in file] )                                   -- format 0.0%; 0% rather than blank

RowFlow: Plot rows in file =
    CALCULATE ( SUM ( RowFlow[n] ), RowFlow[source] = "plots", RowFlow[step_order] = 1 )

RowFlow: Plots in model table =
    CALCULATE ( SUM ( RowFlow[n] ), RowFlow[source] = "plots", RowFlow[step_order] = 4 )

ModelResults: Baseline RMSE =
    CALCULATE ( MIN ( ModelResults[rmse] ), ModelResults[is_baseline] = TRUE () )

ModelResults: Best RMSE =
    CALCULATE ( MIN ( ModelResults[rmse] ), ModelResults[is_baseline] = FALSE () )

ModelResults: Best MAE =
    CALCULATE ( MIN ( ModelResults[mae] ), ModelResults[is_baseline] = FALSE () )

ModelResults: RMSE gain vs baseline =
    DIVIDE ( [Baseline RMSE] - [Best RMSE], [Baseline RMSE] )   -- format 0.0%

ModelResults: Held-out fires =
    MAX ( ModelResults[n_fires] )

Predictions: Mean absolute error =
    AVERAGEX ( Predictions, ABS ( Predictions[actual] - Predictions[predicted] ) )

-- The model shown on page 2: the one picked in the slicer, else the best model.
ModelResults: Shown model =
    IF ( HASONEVALUE ( ModelResults[model] ), VALUES ( ModelResults[model] ),
         MAXX ( TOPN ( 1, FILTER ( ALL ( ModelResults ), ModelResults[is_baseline] = FALSE () ),
                       ModelResults[rmse], ASC ),
                ModelResults[model] ) )

Predictions: Predicted (shown model) =
    VAR m = [Shown model]
    RETURN CALCULATE ( AVERAGE ( Predictions[predicted] ), REMOVEFILTERS ( ModelResults ),
                       Predictions[model] = m )

Importance: Importance (shown model) =
    VAR m = [Shown model]
    RETURN CALCULATE ( AVERAGE ( Importance[importance] ), REMOVEFILTERS ( ModelResults ),
                       Importance[model] = m )
```

The last three keep page 2 honest. Without them, the scatter and the importance
chart would average every model together when no model is picked.

## Scatter plots

Put `plot_key` in **Values** (the field well the project file calls
`Category`). If you leave it out, Power BI averages all points into one. The
predicted-vs-measured chart uses `Predicted (shown model)` on the Y axis. It
shows the best model until you pick another one in the slicer.

## If the connector fails

Use ODBC instead:

1. Install the **psqlODBC** driver (64-bit) from postgresql.org or Stack Builder.
2. Open *ODBC Data Sources (64-bit)* → **User DSN** → **Add** →
   *PostgreSQL Unicode(x64)*. Set data source `firecarbon`, database `firecarbon`,
   server `localhost`, port `5432`, user `bi_reader`.
3. In Power BI: *Get data → ODBC → DSN firecarbon*, then pick the `mart` and
   `ml` views listed above.
4. Keep the table names in the table above so the measures still work.

## Saving

Save with Ctrl+S. The project stays a `.pbip` in `powerbi\`. The `.pbi\`
folders hold local settings and a data cache; `.gitignore` keeps them out of
git.
