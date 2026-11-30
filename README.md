# Carbon emission from boreal fires

Predicts how much above-ground carbon burned (`ag_c_combusted`, g C m⁻²) at
boreal fire plots, from Landsat 8 bands, dNBR and fire weather. PostgreSQL
checks and joins the data, AutoML (FLAML) compares the models, and Power BI
shows the results.

## Run

```powershell
pip install -r requirements.txt
.\run.ps1                         # PostgreSQL: load, check, join, build the model table
python ml\automl.py --budget 60   # AutoML quick test (about 1 minute)
python ml\automl.py               # AutoML full search (about 3 minutes)
```

Then open `powerbi\FireCarbon.pbip` and click **Refresh**
(see [docs/powerbi.md](docs/powerbi.md)).

You need PostgreSQL with `psql` on the PATH, a database `firecarbon` and a
read-only login `bi_reader`. Put the two data files in `data\`.

**AutoML:** FLAML tunes LightGBM, random forest, extra trees and XGBoost. Each
model is tested on fires it has not seen, with all plots of a fire held out
together, and compared with a baseline that predicts the mean.

## Data checks

A *drop* removes a row and a *flag* keeps it. The run stops if more than 20% of
the plot rows would be dropped.

![Rows per check](docs/checks_rows.png)

![What each check found](docs/checks_table.png)

## Results

Random forest is the only model that clearly beats the baseline: RMSE 353 vs
378 g C m⁻², MAE 249 vs 273. SR_B5 (near infrared) and wind speed matter most.

![Model comparison](docs/results_models.png)

![Feature importance](docs/results_importance.png)

![Predicted vs measured](docs/results_scatter.png)

## Data sources

- Field plots: Walker, X.J., et al. 2020. *ABoVE: Synthesis of Burned and
  Unburned Forest Site Data, AK and Canada, 1983–2016.* ORNL DAAC.
  [doi:10.3334/ORNLDAAC/1744](https://doi.org/10.3334/ORNLDAAC/1744)
- Satellite: Landsat 8 Collection 2 Level-2 surface reflectance (U.S. Geological
  Survey), sampled with Google Earth Engine.
