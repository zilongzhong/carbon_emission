"""Build powerbi/FireCarbon.pbip: data checks (page 1) and model results (page 2).

Reads the PostgreSQL views in mart and ml (run .\\run.ps1 and ml\\automl.py
first). Connect as bi_reader; see docs\\powerbi.md.

Run:  .venv\\Scripts\\python tools\\build_powerbi_ml.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pbip import (col, lit, meas, model_files, report_files, series_colours,  # noqa: E402
                  table_tmdl, text, visual, write_project)

ROOT = Path(__file__).resolve().parents[1]
NAME = "FireCarbon"
S, D, I, B = "string", "double", "int64", "boolean"


def pg(schema, view, cols):
    nums = [c for c, t, _ in cols if t in (D, I)]
    typed = ", ".join('{"%s", %s}' % (c, "Int64.Type" if t == I else "type number")
                      for c, t, _ in cols if c in nums)
    return [
        "let",
        "    Source = PostgreSQL.Database(PgServer, PgDatabase),",
        f'    View = Source{{[Schema="{schema}", Item="{view}"]}}[Data],',
        f"    Typed = Table.TransformColumnTypes(View, {{{typed}}})",
        "in",
        "    Typed",
    ]


f1 = {"formatString": "#,0.0"}
f3 = {"formatString": "0.000"}
n0 = {"formatString": "#,0"}
COLS = {
    "RejectSummary": ("mart", "v_reject_summary", [
        ("source", S, {}), ("severity", S, {}), ("check_name", S, {}), ("n_rows", I, n0),
        ("pct_of_source", D, f1), ("explanation", S, {})]),
    "RejectDetail": ("mart", "v_reject_detail", [
        ("source", S, {}), ("file_line", I, {"formatString": "0"}), ("record_id", S, {}),
        ("check_name", S, {}), ("severity", S, {}), ("detail", S, {})]),
    "RowFlow": ("mart", "v_row_flow", [
        ("source", S, {}), ("step_order", I, {"formatString": "0"}), ("step", S, {"sortByColumn": "step_order"}),
        ("n", I, n0)]),
    "ModelResults": ("ml", "v_model_results", [
        ("run_id", S, {}), ("model", S, {}), ("is_baseline", B, {}), ("rmse", D, f1), ("mae", D, f1),
        ("beats_baseline", B, {}), ("best_config", S, {}), ("budget_s", I, n0),
        ("n_plots", I, n0), ("n_fires", I, n0), ("n_folds", I, n0)]),
    "Predictions": ("ml", "v_predictions", [
        ("run_id", S, {}), ("model", S, {}), ("plot_key", S, {}), ("fire_id", S, {}),
        ("fold", I, {"formatString": "0"}), ("actual", D, f1), ("predicted", D, f1),
        ("burn_year", S, {}), ("project_name", S, {})]),
    "FoldResults": ("ml", "v_fold_results", [
        ("run_id", S, {}), ("model", S, {}), ("fold", I, {"formatString": "0"}), ("test_fires", S, {}),
        ("n_test", I, n0), ("rmse", D, f1), ("mae", D, f1)]),
    "Importance": ("ml", "v_feature_importance", [
        ("run_id", S, {}), ("model", S, {}), ("feature", S, {}), ("importance", D, f1)]),
}

# The 14 measures listed in docs\powerbi.md (keep the two in sync).
MEASURES = {
    "RejectSummary": [
        ("Rows dropped", 'CALCULATE ( SUM ( RejectSummary[n_rows] ), RejectSummary[severity] = "drop" )', "#,0"),
        ("Rows flagged", 'CALCULATE ( SUM ( RejectSummary[n_rows] ), RejectSummary[severity] = "flag" )', "#,0"),
        ("Plot drop rate", 'DIVIDE ( COALESCE ( CALCULATE ( SUM ( RejectSummary[n_rows] ), RejectSummary[severity] = "drop", '
                           'RejectSummary[source] = "plots" ), 0 ), [Plot rows in file] )', "0.0%"),
    ],
    "RowFlow": [
        ("Plot rows in file", 'CALCULATE ( SUM ( RowFlow[n] ), RowFlow[source] = "plots", RowFlow[step_order] = 1 )', "#,0"),
        ("Plots in model table", 'CALCULATE ( SUM ( RowFlow[n] ), RowFlow[source] = "plots", RowFlow[step_order] = 4 )', "#,0"),
    ],
    "ModelResults": [
        ("Baseline RMSE", "CALCULATE ( MIN ( ModelResults[rmse] ), ModelResults[is_baseline] = TRUE () )", "#,0.0"),
        ("Best RMSE", "CALCULATE ( MIN ( ModelResults[rmse] ), ModelResults[is_baseline] = FALSE () )", "#,0.0"),
        ("Best MAE", "CALCULATE ( MIN ( ModelResults[mae] ), ModelResults[is_baseline] = FALSE () )", "#,0.0"),
        ("RMSE gain vs baseline", "DIVIDE ( [Baseline RMSE] - [Best RMSE], [Baseline RMSE] )", "0.0%"),
        ("Held-out fires", "MAX ( ModelResults[n_fires] )", "#,0"),
        ("Shown model",
         "IF ( HASONEVALUE ( ModelResults[model] ), VALUES ( ModelResults[model] ), "
         "MAXX ( TOPN ( 1, FILTER ( ALL ( ModelResults ), ModelResults[is_baseline] = FALSE () ), "
         "ModelResults[rmse], ASC ), ModelResults[model] ) )", "General"),
    ],
    "Predictions": [
        ("Mean absolute error", "AVERAGEX ( Predictions, ABS ( Predictions[actual] - Predictions[predicted] ) )", "#,0.0"),
        ("Predicted (shown model)",
         "VAR m = [Shown model] RETURN CALCULATE ( AVERAGE ( Predictions[predicted] ), "
         "REMOVEFILTERS ( ModelResults ), Predictions[model] = m )", "#,0.0"),
    ],
    "Importance": [
        ("Importance (shown model)",
         "VAR m = [Shown model] RETURN CALCULATE ( AVERAGE ( Importance[importance] ), "
         "REMOVEFILTERS ( ModelResults ), Importance[model] = m )", "#,0.0"),
    ],
}
assert sum(len(v) for v in MEASURES.values()) == 14

tables = {t: table_tmdl(t, cols, pg(schema, view, cols), MEASURES.get(t, ()))
          for t, (schema, view, cols) in COLS.items()}
# ModelResults has one row per model in the latest run: it filters the other model tables.
rels = [(f"{t}.model", "ModelResults.model", False) for t in ("Predictions", "FoldResults", "Importance")]
model = model_files(tables, rels, {"PgServer": "localhost", "PgDatabase": "firecarbon"})

SEV = {"drop": "#C0392B", "flag": "#E0A526"}
BASE_GREY = {"Baseline (mean)": "#9AA0A6"}
labels = {"labels": [{"properties": {"show": lit("true")}}]}


def total(table, c):
    return {"Aggregation": {"Expression": col(table, c), "Function": 0}}   # Sum


def card(name, m, table, title, x, z):
    return visual(name, "card", (x, 10, 300, 110, z), {"Values": [meas(table, m)]}, title)


pages = {
    "checks": {"displayName": "Data checks", "visuals": [
        card("cRows", "Plot rows in file", "RowFlow", "Plot rows in the file", 10, 1),
        card("cDrop", "Rows dropped", "RejectSummary", "Rows dropped (both files)", 325, 2),
        card("cFlag", "Rows flagged", "RejectSummary", "Rows flagged (kept, reported)", 640, 3),
        card("cRate", "Plot drop rate", "RejectSummary", "Plot drop rate (stop rule at 20%)", 955, 4),
        visual("byCheck", "clusteredBarChart", (10, 130, 620, 300, 5), {
            "Category": [col("RejectSummary", "check_name")],
            "Series": [col("RejectSummary", "severity")],
            "Y": [total("RejectSummary", "n_rows")],
        }, "Rows per check (red = drop, amber = flag)",
            objects={"dataPoint": series_colours(col("RejectSummary", "severity"), SEV), **labels}),
        visual("flow", "clusteredColumnChart", (640, 130, 630, 300, 6), {
            "Category": [col("RowFlow", "step")],
            "Series": [col("RowFlow", "source")],
            "Y": [total("RowFlow", "n")],
        }, "Rows through the pipeline", sort=col("RowFlow", "step_order"), objects=labels),
        visual("summary", "tableEx", (10, 440, 1260, 270, 7), {"Values": [
            col("RejectSummary", c) for c in ("source", "severity", "check_name", "n_rows", "pct_of_source",
                                              "explanation")]},
            "What each check found"),
    ]},
    "results": {"displayName": "Model results", "visuals": [
        card("cMae", "Best MAE", "ModelResults", "Best MAE (g C m-2)", 10, 1),
        card("cBest", "Best RMSE", "ModelResults", "Best RMSE (g C m-2)", 325, 2),
        card("cBase", "Baseline RMSE", "ModelResults", "Baseline RMSE (predicts the mean)", 640, 3),
        card("cGain", "RMSE gain vs baseline", "ModelResults", "RMSE improvement over baseline", 955, 4),
        visual("rmseByModel", "clusteredBarChart", (10, 130, 420, 290, 5), {
            "Category": [col("ModelResults", "model")],
            "Y": [{"Aggregation": {"Expression": col("ModelResults", "rmse"), "Function": 1}}],
        }, "RMSE on held-out fires (lower is better; grey = baseline)", sort={"Aggregation": {"Expression": col("ModelResults", "rmse"), "Function": 1}},
            objects={"dataPoint": series_colours(col("ModelResults", "model"), BASE_GREY), **labels}),
        visual("slModel", "slicer", (440, 130, 200, 170, 6),
               {"Values": [col("ModelResults", "model")]}, "Model (filters the charts)"),
        visual("cShown", "card", (440, 310, 200, 110, 11),
               {"Values": [meas("ModelResults", "Shown model")]}, "Model shown in the charts",
               objects={"labels": [{"properties": {"fontSize": lit("14D")}}]}),
        visual("predVsActual", "scatterChart", (650, 130, 620, 290, 7), {
            "Category": [col("Predictions", "plot_key")],
            "Series": [col("Predictions", "burn_year")],
            "X": [{"Aggregation": {"Expression": col("Predictions", "actual"), "Function": 1}}],
            "Y": [meas("Predictions", "Predicted (shown model)")],
        }, "Predicted vs measured ag_c_combusted, held-out fires (best model, or the one picked)"),
        visual("importance", "clusteredBarChart", (10, 430, 420, 280, 8), {
            "Category": [col("Importance", "feature")],
            "Y": [meas("Importance", "Importance (shown model)")],
        }, "Permutation importance, best model or the one picked (RMSE increase when shuffled)",
            sort=(meas("Importance", "Importance (shown model)"), "Descending"), objects=labels),
        visual("modelTable", "tableEx", (440, 430, 830, 150, 9), {"Values": [
            col("ModelResults", c) for c in ("model", "rmse", "mae", "beats_baseline")]},
            "Model comparison"),
        visual("foldTable", "tableEx", (440, 590, 830, 120, 10), {"Values": [
            col("FoldResults", c) for c in ("model", "fold", "test_fires", "n_test", "rmse", "mae")]},
            "Per fold: which fires were held out"),
    ]},
}

out = write_project(ROOT / "powerbi", NAME, model, report_files(pages, f"{NAME}.SemanticModel"))
print(f"wrote {out} ({sum(len(p['visuals']) for p in pages.values())} visuals on {len(pages)} pages)")
