# Carbon emission from boreal fires

Predicts how much above-ground carbon burned at boreal fire plots
(`ag_c_combusted`, g C m⁻²). The predictors are Landsat 8 bands, dNBR and
fire-day weather. PostgreSQL checks and joins the data, FLAML (AutoML) trains
and compares the models, and Power BI shows the results.

## Data (not included)

Put these two files in `data\`. The folder is git-ignored.

| File | Contents |
|---|---|
| `AK_CA_Burned_Plot_Data_1983_2016.csv` | ABoVE field plots: carbon burned and fire weather ([Walker et al. 2020, ORNL DAAC](https://doi.org/10.3334/ORNLDAAC/1744)) |
| `AGC_bands_dNBR_1415.csv` | Landsat 8 surface reflectance (SR_B2–SR_B7) and dNBR, sampled in Google Earth Engine at the plot locations (2014–2015 fires) |

The files share no ID column. Each Landsat row is linked to the nearest field
plot with the same burn year, within 30 m.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

You also need PostgreSQL, with `psql` on the PATH, and:

- a database `firecarbon`
- a read-only login `bi_reader` (`CREATE ROLE bi_reader LOGIN PASSWORD '...';`)
- connection settings in `PGHOST`, `PGDATABASE` and `PGUSER`, and the
  password in `pgpass.conf`

## Run

**1. Database:** load, check, clean, join, and build the model table and report views.

```powershell
.\run.ps1
```

**2. AutoML:** train and compare the models.

```powershell
python ml\automl.py --budget 60   # quick test, about 1 minute
python ml\automl.py               # full search, about 3 minutes
```

`ml\automl.py` reads `ml.features` (400 plots from 19 fires). It then:

- tunes four model types with FLAML: LightGBM, random forest, extra trees and XGBoost
- tests them on **fires they have not seen**: 5 folds, with all plots of a fire held out together
- compares each one with a baseline that always predicts the mean
- prints RMSE and MAE, and saves the predictions, errors per fold and feature
  importance to `ml.*` tables for Power BI

**3. Power BI:** open `powerbi\FireCarbon.pbip`, click **Refresh**, and sign in
as `bi_reader`. See [docs/powerbi.md](docs/powerbi.md) for details.

## Data checks

`sql\40_checks.sql` tests every row. A **drop** removes the row. A **flag**
keeps it and reports the problem. If more than 20% of the plot rows would be
dropped, the run stops.

- 13 duplicate Landsat rows are dropped.
- 289 Landsat rows are flagged because their own carbon values belong to other
  plots: the 2014 export attached them by row position. The model therefore
  always takes carbon from the field-plot file.

![Data checks](docs/powerbi_checks.png)

## Results

Errors on held-out fires, ag_c_combusted in g C m⁻², latest 3-minute run:

| Model | RMSE | MAE |
|---|---|---|
| **Random forest** | **353.2** | **249.1** |
| XGBoost | 364.0 | 257.6 |
| LightGBM | 368.1 | 256.3 |
| Baseline (mean) | 377.6 | 273.1 |
| Extra trees | 379.2 | 276.2 |

Random forest beats the baseline in all 5 folds: RMSE is 6.5% lower and MAE
9% lower. The other models are within 5% of the baseline. The most useful
predictors are SR_B5 (near infrared) and wind speed. The numbers shift a
little from run to run.

![Model results](docs/powerbi_results.png)

## Repository

| Folder | Contents |
|---|---|
| `sql\` | pipeline, run in name order by `run.ps1` |
| `ml\` | AutoML script |
| `powerbi\` | Power BI projects: `FireCarbon` (checks and results), `CarbonPlots` (map and carbon statistics) |
| `tools\` | generators for the raw tables and the Power BI projects |
| `docs\` | Power BI guide and screenshots |
