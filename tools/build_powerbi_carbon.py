"""Build powerbi/CarbonPlots.pbip, a report on the PostgreSQL mart views.

Reads (run .\\run.ps1 first): mart.field_plots, mart.carbon_long,
mart.carbon_stats, mart.pipeline_counts in database firecarbon on localhost.

Pages
  Field plots   spatial distribution of the valid linked plots, 2014 vs 2015,
                bubble size = ag_c_combusted (left) and bg_c_combusted (right)
  Carbon stats  mean and median per burn year, ag_c_combusted vs bg_c_combusted
                in different colours, plus the SQL summary table

Run:  .venv\\Scripts\\python tools\\build_powerbi_carbon.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pbip import (avg, col, lit, meas, model_files, report_files, series_colours, text,  # noqa: E402
                  table_tmdl, visual, write_project)

ROOT = Path(__file__).resolve().parents[1]
NAME = "CarbonPlots"
YEAR_COLOURS = {"2014": "#2A6FBB", "2015": "#E08A1E"}                   # blue / amber
VAR_COLOURS = {"ag_c_combusted": "#3B9E5A", "bg_c_combusted": "#8C5A2B"}  # green / brown


def pg_source(view, number_cols):
    types = ", ".join('{"%s", type number}' % c for c in number_cols)
    return [
        "let",
        "    Source = PostgreSQL.Database(PgServer, PgDatabase),",
        f'    View = Source{{[Schema="mart", Item="{view}"]}}[Data],',
        f"    Typed = Table.TransformColumnTypes(View, {{{types}}})",
        "in",
        "    Typed",
    ]


S, D, I = "string", "double", "int64"
num = {"formatString": "#,0.0"}
FIELD_COLS = [("plot_id", S, {}), ("project_name", S, {}), ("site", S, {}), ("burn_year", S, {}),
              ("ecoregion", S, {}), ("latitude", D, {"dataCategory": "Latitude"}),
              ("longitude", D, {"dataCategory": "Longitude"}), ("dob", D, {"formatString": "0.0"}),
              ("ag_c_combusted", D, num), ("bg_c_combusted", D, num),
              ("n_agc_rows", I, {"formatString": "0"}), ("dist_m", D, {"formatString": "0.0"}),
              ("ag_class", S, {}), ("bg_class", S, {})]
LONG_COLS = [("plot_id", S, {}), ("burn_year", S, {}), ("variable", S, {}), ("value", D, num)]
STAT_COLS = [("burn_year", S, {}), ("variable", S, {}), ("n", I, {"formatString": "0"})] + \
            [(c, D, num) for c in ("mean", "sd", "min", "p25", "median", "p75", "max")]
COUNT_COLS = [("burn_year", S, {})] + [(c, I, {"formatString": "#,0"}) for c in
                                       ("agc_rows", "agc_rows_linked", "linked_plots",
                                        "plots_rejected", "plots_valid")]


def numeric(cols):
    return [c for c, t, _ in cols if t == D]


tables = {
    "FieldPlots": table_tmdl("FieldPlots", FIELD_COLS, pg_source("field_plots", numeric(FIELD_COLS)),
                             [("Valid plots", "COUNTROWS ( FieldPlots )", "#,0")]),
    "CarbonLong": table_tmdl("CarbonLong", LONG_COLS, pg_source("carbon_long", numeric(LONG_COLS)), [
        ("Mean carbon", "AVERAGE ( CarbonLong[value] )", "#,0"),
        ("Median carbon", "MEDIAN ( CarbonLong[value] )", "#,0"),
        ("SD carbon", "STDEV.S ( CarbonLong[value] )", "#,0"),
    ]),
    "CarbonStats": table_tmdl("CarbonStats", STAT_COLS, pg_source("carbon_stats", numeric(STAT_COLS))),
    "PipelineCounts": table_tmdl("PipelineCounts", COUNT_COLS, pg_source("pipeline_counts", [])),
}
model = model_files(tables, [("CarbonLong.plot_id", "FieldPlots.plot_id", False)],
                    {"PgServer": "localhost", "PgDatabase": "firecarbon"})

labels_on = {"labels": [{"properties": {"show": lit("true")}}]}
year_series = {"dataPoint": series_colours(col("FieldPlots", "burn_year"), YEAR_COLOURS)}
var_series = {"dataPoint": series_colours(col("CarbonLong", "variable"), VAR_COLOURS), **labels_on}


def year_filter(year):
    return {"filters": [{
        "name": f"year{year}",
        "field": col("FieldPlots", "burn_year"),
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "f", "Entity": "FieldPlots", "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "f"}},
                                            "Property": "burn_year"}}],
                "Values": [[{"Literal": {"Value": f"'{year}'"}}]]}}}],
        },
    }]}


CLASS_COLOURS = {  # light -> dark, same hues as the stats page (green = AG, brown = BG)
    "ag_c_combusted": ("ag_class", {"0-100": "#C7E9C0", "100-300": "#74C476",
                                    "300-600": "#31A354", "600+": "#00441B"}),
    "bg_c_combusted": ("bg_class", {"0-1000": "#F6E0C4", "1000-2500": "#D9A066",
                                    "2500-4000": "#A0622D", "4000+": "#4A2A0C"}),
}


def plot_map(name, year, var, pos):
    """One burn year per chart (each zooms to its own region); one small dot per
    plot, coloured light -> dark by carbon class."""
    class_col, colours = CLASS_COLOURS[var]
    v = visual(name, "scatterChart", pos, {
        "Category": [col("FieldPlots", "plot_id")],
        "Series": [col("FieldPlots", class_col)],
        "X": [avg("FieldPlots", "longitude")],
        "Y": [avg("FieldPlots", "latitude")],
        "Tooltips": [avg("FieldPlots", "ag_c_combusted"), avg("FieldPlots", "bg_c_combusted")],
    }, f"{year} field plots by {var} class (g C m-2)", objects={
        "dataPoint": series_colours(col("FieldPlots", class_col), colours),
        "bubbles": [{"properties": {"bubbleSize": lit("-8L")}}],
    })
    v["filterConfig"] = year_filter(year)
    return v


def by_year(name, measure, title, x, y, w, h, z):
    return visual(name, "clusteredColumnChart", (x, y, w, h, z), {
        "Category": [col("CarbonLong", "burn_year")],
        "Series": [col("CarbonLong", "variable")],
        "Y": [meas("CarbonLong", measure)],
    }, title, sort=col("CarbonLong", "burn_year"), objects=var_series)


pages = {
    "plots": {"displayName": "Field plots", "visuals": [
        plot_map("map14ag", 2014, "ag_c_combusted", (10, 10, 625, 345, 1)),
        plot_map("map14bg", 2014, "bg_c_combusted", (645, 10, 625, 345, 2)),
        plot_map("map15ag", 2015, "ag_c_combusted", (10, 365, 625, 345, 3)),
        plot_map("map15bg", 2015, "bg_c_combusted", (645, 365, 625, 345, 4)),
    ]},
    "stats": {"displayName": "Carbon stats", "visuals": [
        by_year("colMean", "Mean carbon", "Mean combusted carbon (g C m-2) by burn year", 10, 10, 625, 300, 1),
        by_year("colMedian", "Median carbon", "Median combusted carbon (g C m-2) by burn year",
                645, 10, 625, 300, 2),
        visual("statTable", "tableEx", (10, 320, 760, 190, 3), {"Values": [
            col("CarbonStats", c) for c, _, _ in STAT_COLS]},
            "Summary statistics from PostgreSQL (mart.carbon_stats)"),
        visual("counts", "tableEx", (10, 520, 760, 190, 5), {"Values": [
            col("PipelineCounts", c) for c, _, _ in COUNT_COLS]},
            "Rows at each step (AGC points linked to plots by location, then -9999 rows removed)"),
        visual("agVsBg", "scatterChart", (780, 320, 490, 390, 4), {
            "Category": [col("FieldPlots", "plot_id")],
            "Series": [col("FieldPlots", "burn_year")],
            "X": [avg("FieldPlots", "ag_c_combusted")],
            "Y": [avg("FieldPlots", "bg_c_combusted")],
        }, "ag_c_combusted vs bg_c_combusted, one point per plot", objects=year_series),
    ]},
}

out = write_project(ROOT / "powerbi", NAME, model, report_files(pages, f"{NAME}.SemanticModel"))
print(f"wrote {out} ({sum(len(p['visuals']) for p in pages.values())} visuals on {len(pages)} pages)")
