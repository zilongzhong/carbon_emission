"""Helpers for writing a Power BI Project (PBIR report + TMDL semantic model).

Schema versions match Power BI Desktop 2.160 (Nov 2026).
"""
import json
import shutil
import uuid
from pathlib import Path

T = "\t"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/{}/schema.json"


def tag(*parts):
    """Deterministic lineage tag, so rebuilds don't churn the files."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "pbip/" + "/".join(parts)))


def q(name):
    """Quote a TMDL object name when needed."""
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


# ----------------------------------------------------------------- model --
def table_tmdl(table, cols, m_lines, measures=()):
    """cols: [(name, dataType, {extra props})]; measures: [(name, dax, formatString)]."""
    L = [f"table {table}", f"{T}lineageTag: {tag(table)}", ""]
    for name, expr, fmt in measures:
        L += [f"{T}measure {q(name)} = {expr}", f"{T*2}formatString: {fmt}",
              f"{T*2}lineageTag: {tag(table, 'm', name)}", ""]
    for name, dtype, extra in cols:
        L += [f"{T}column {name}", f"{T*2}dataType: {dtype}"]
        L += [f"{T*2}{k}: {v}" for k, v in extra.items()]
        L += [f"{T*2}lineageTag: {tag(table, name)}", f"{T*2}summarizeBy: none",
              f"{T*2}sourceColumn: {name}", "", f"{T*2}annotation SummarizationSetBy = User", ""]
    L += [f"{T}partition {table} = m", f"{T*2}mode: import", f"{T*2}source ="]
    L += [T * 4 + line for line in m_lines]
    L += ["", f"{T}annotation PBI_ResultType = Table", ""]
    return "\n".join(L)


def text_parameter(name, value):
    return "\n".join([
        f'expression {name} = "{value}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"{T}lineageTag: {tag('param', name)}", "", f"{T}annotation PBI_ResultType = Text", "", ""])


def model_files(tables, relationships, parameters):
    """tables: {name: tmdl}; relationships: [(from 'T.c', to 'T.c', both_directions)]."""
    files = {
        "definition.pbism": json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
            "version": "4.2", "settings": {}}, indent=2),
        "definition/database.tmdl": "database\n\tcompatibilityLevel: 1600\n",
        "definition/model.tmdl": "\n".join(
            ["model Model", f"{T}culture: en-US", f"{T}defaultPowerBIDataSourceVersion: powerBI_V3",
             f"{T}sourceQueryCulture: en-US", f"{T}dataAccessOptions", f"{T*2}legacyRedirects",
             f"{T*2}returnErrorValuesAsNull", "",
             "annotation PBI_QueryOrder = " + json.dumps(list(parameters) + list(tables)), "",
             "annotation __PBI_TimeIntelligenceEnabled = 0", ""]
            + [f"ref table {t}" for t in tables] + [""]),
        "definition/expressions.tmdl": "".join(text_parameter(k, v) for k, v in parameters.items()),
        "definition/relationships.tmdl": "\n".join(
            sum(([f"relationship {tag('rel', f, t)}"]
                 + ([f"{T}crossFilteringBehavior: bothDirections"] if both else [])
                 + [f"{T}fromColumn: {f}", f"{T}toColumn: {t}", ""]
                 for f, t, both in relationships), [])),
    }
    for name, tmdl in tables.items():
        files[f"definition/tables/{name}.tmdl"] = tmdl
    return files


# ---------------------------------------------------------------- report --
def col(table, name):
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def meas(table, name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def avg(table, name):
    return {"Aggregation": {"Expression": col(table, name), "Function": 1}}


def proj(field):
    if "Aggregation" in field:
        c = field["Aggregation"]["Expression"]["Column"]
        fn, word = {0: ("Sum", "Sum"), 1: ("Avg", "Average")}[field["Aggregation"]["Function"]]
        return {"field": field, "queryRef": f'{fn}({c["Expression"]["SourceRef"]["Entity"]}.{c["Property"]})',
                "nativeQueryRef": f'{word} of {c["Property"]}'}
    c = field.get("Column") or field["Measure"]
    return {"field": field, "queryRef": f'{c["Expression"]["SourceRef"]["Entity"]}.{c["Property"]}',
            "nativeQueryRef": c["Property"]}


def lit(value):
    return {"expr": {"Literal": {"Value": value}}}


def text(s):
    return lit("'" + s.replace("'", "''") + "'")


def series_colours(field, colours):
    """dataPoint fills keyed on the values of a Series/legend column."""
    return [{"properties": {"fill": {"solid": {"color": text(hexc)}}},
             "selector": {"data": [{"scopeId": {"Comparison": {
                 "ComparisonKind": 0, "Left": field, "Right": {"Literal": {"Value": f"'{val}'"}}}}}]}}
            for val, hexc in colours.items()]


def visual(name, vtype, pos, roles, title=None, sort=None, objects=None):
    x, y, w, h, z = pos
    v = {"visualType": vtype,
         "query": {"queryState": {r: {"projections": [proj(f) for f in fs]} for r, fs in roles.items()}},
         "drillFilterOtherVisuals": True}
    if sort is not None:
        field, direction = sort if isinstance(sort, tuple) else (sort, "Ascending")
        v["query"]["sortDefinition"] = {"sort": [{"field": field, "direction": direction}],
                                        "isDefaultSort": True}
    if objects:
        v["objects"] = objects
    if title:
        v["visualContainerObjects"] = {"title": [{"properties": {"show": lit("true"), "text": text(title)}}]}
    return {"$schema": SCHEMA.format("visualContainer/2.15.0"), "name": name,
            "position": {"x": x, "y": y, "z": z, "width": w, "height": h, "tabOrder": z}, "visual": v}


def report_files(pages, model_folder):
    """pages: {id: {'displayName': str, 'visuals': [...], 'filterConfig'?: {...}}} in page order."""
    files = {
        "definition.pbir": json.dumps({
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
            "version": "4.0", "datasetReference": {"byPath": {"path": f"../{model_folder}"}}}, indent=2),
        "definition/version.json": json.dumps({"$schema": SCHEMA.format("versionMetadata/1.0.0"),
                                               "version": "2.0.0"}, indent=2),
        "definition/report.json": json.dumps({"$schema": SCHEMA.format("report/3.4.0"),
                                              "themeCollection": {}}, indent=2),
        "definition/pages/pages.json": json.dumps({"$schema": SCHEMA.format("pagesMetadata/1.1.0"),
                                                   "pageOrder": list(pages),
                                                   "activePageName": next(iter(pages))}, indent=2),
    }
    for pid, page in pages.items():
        pj = {"$schema": SCHEMA.format("page/2.1.0"), "name": pid, "displayName": page["displayName"],
              "displayOption": "FitToPage", "height": 720, "width": 1280}
        if "filterConfig" in page:
            pj["filterConfig"] = page["filterConfig"]
        files[f"definition/pages/{pid}/page.json"] = json.dumps(pj, indent=2)
        for v in page["visuals"]:
            files[f"definition/pages/{pid}/visuals/{v['name']}/visual.json"] = json.dumps(v, indent=2)
    return files


def write_project(out_dir: Path, name, model, report):
    for sub in (f"{name}.Report", f"{name}.SemanticModel"):
        for part in ("definition", "definition.pbir", "definition.pbism"):
            p = out_dir / sub / part   # keep .pbi/ (local settings, cache) if present
            if p.is_dir():
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()
    for base, files in ((out_dir / f"{name}.SemanticModel", model), (out_dir / f"{name}.Report", report)):
        for rel, content in files.items():
            p = base / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
    (out_dir / f"{name}.pbip").write_text(json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{name}.Report"}}],
        "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    return out_dir / f"{name}.pbip"
