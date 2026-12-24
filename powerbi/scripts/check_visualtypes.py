#!/usr/bin/env python3
"""Check that a PBIR report only uses built-in visual types, with role names those types have.

Fails on
  (a) a visualType outside ROLES. Desktop shows "To see this custom visual, add it to this report
      first: <type>" for types it does not know, for example stackedColumnChart;
  (b) a role name in visual.query.queryState that the visualType does not have.

The PBIR JSON schema cannot catch either: visualType is a free string and queryState takes any key.

    python powerbi/scripts/check_visualtypes.py                        # this repo's powerbi/*.Report
    python powerbi/scripts/check_visualtypes.py --report DIR           # any other X.Report folder

DIR is the folder that contains definition/. Only the report is read, never the semantic model, so
the script works on any PBIR report. Prints the types and roles in use, one FAIL line per problem
(page, visual, type, role), and exits 1 if there are any. Standard library only.

Evidence behind ROLES
  Samples   Every visualType and role set in the 58 PBIX files of Microsoft's
            powerbi-desktop-samples repo (saved by Desktop; legacy Layout and PBIR).
  Northbank A Desktop-saved PBIR report: barChart, card, clusteredColumnChart, lineChart,
            lineClusteredColumnComboChart, slicer, tableEx. Adds nothing beyond the samples.
  Theme     Microsoft's report theme schema 5.79, which names the built-in types and their
            formatting objects. It lists all types below except basicShape (the old shape) and
            esriVisual (ArcGIS, ships with Desktop), which come from the samples.

The first string of each entry holds the roles seen in the samples. The second holds roles the samples
did not use, each allowed for one of these reasons:
  Rows      small multiples: the theme schema gives the type a smallMultiplesLayout object.
  Y2        secondary axis: the theme schema gives the type a y2Axis object.
  Series    legend: the theme schema gives the type a legend object.
  Tooltips  the Tooltips field well, seen on sibling types.
  Gradient  the old color saturation well, seen on columnChart; bar/column siblings only.
  Others    field wells Desktop offers: gauge minimum and maximum, map latitude (Y) and longitude (X),
            and Values for R and Python visuals. These internal names were written from knowledge of
            Desktop, not taken from a saved file or a docs page.
If Desktop itself saves a role or type that fails here, add it with its source.

Left out on purpose: custom visuals (names carrying a GUID or publisher id), and scorecard and rdlVisual,
which are in the theme schema but for which there is no evidence of role names.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

POWERBI = Path(__file__).resolve().parents[1]

# visualType: (roles seen in the samples, further valid roles)
ROLES = {
    # Bar and column. columnChart and barChart are the STACKED charts.
    "barChart": ("Category Rows Series Tooltips Y", "Gradient"),
    "columnChart": ("Category Gradient Series Tooltips Y", "Rows"),
    "clusteredBarChart": ("Category Rows Series Y", "Gradient Tooltips"),
    "clusteredColumnChart": ("Category Rows Series Tooltips Y", "Gradient"),
    "hundredPercentStackedBarChart": ("Category Series Y", "Rows Tooltips"),
    "hundredPercentStackedColumnChart": ("Category Series Y", "Rows Tooltips"),
    # Line, area, combo, ribbon
    "lineChart": ("Category Rows Series Tooltips Y Y2", ""),
    "areaChart": ("Category Rows Series Y", "Tooltips Y2"),
    "stackedAreaChart": ("Category Series Y", "Rows Tooltips Y2"),
    "hundredPercentStackedAreaChart": ("Category Series Y", "Rows Tooltips Y2"),
    "lineClusteredColumnComboChart": ("Category Rows Series Y Y2", "Tooltips"),
    "lineStackedColumnComboChart": ("Category Rows Series Tooltips Y Y2", ""),
    "ribbonChart": ("Category Rows Series Y", "Tooltips"),
    # Other charts
    "waterfallChart": ("Breakdown Category Y", "Tooltips"),
    "funnel": ("Category Y", "Tooltips"),
    "scatterChart": ("Category Gradient Play Series Size Tooltips X Y", ""),
    "pieChart": ("Category Series Y", "Tooltips"),
    "donutChart": ("Category Series Y", "Tooltips"),
    "treemap": ("Details Group Tooltips Values", ""),
    "gauge": ("TargetValue Tooltips Y", "MaxValue MinValue"),
    "ganttChart": ("Category EndDate Progress StartDate Task", ""),
    # Maps
    "map": ("Category Series Size Tooltips", "X Y"),
    "filledMap": ("Category Tooltips", "Series X Y"),
    "shapeMap": ("Category Series Tooltips Value", ""),
    "azureMap": ("Category Series Size Tooltips", "X Y"),
    "esriVisual": ("Color Location Size", ""),
    # Cards, tables, slicers. cardVisual is the new card (role Data), card the old one (role Values).
    "card": ("Values", ""),
    "cardVisual": ("Data Rows TrendVisualCategory", ""),
    "multiRowCard": ("Values", ""),
    "kpi": ("Goal Indicator TrendLine", ""),
    "tableEx": ("Values", ""),
    "pivotTable": ("Columns Rows Values", ""),
    "slicer": ("Values", ""),
    "advancedSlicerVisual": ("Label Values", ""),
    "listSlicer": ("Values", ""),
    "textSlicer": ("Values", ""),
    # AI and script visuals. A Q&A visual stores the roles of the chart it last answered with.
    "keyDriversVisual": ("Details ExplainBy Target", ""),
    "decompositionTreeVisual": ("Analyze ExplainBy Tooltips", ""),
    "qnaVisual": ("Category ExplainBy Fields Series Target Values Y", ""),
    "aiNarratives": ("", ""),
    "scriptVisual": ("", "Values"),  # theme schema only, not in the samples
    "pythonVisual": ("", "Values"),  # theme schema only, not in the samples
    # No data roles
    "actionButton": ("", ""),
    "basicShape": ("", ""),
    "bookmarkNavigator": ("", ""),
    "image": ("", ""),
    "pageNavigator": ("", ""),
    "shape": ("", ""),
    "textbox": ("", ""),
}
ALLOWED = {kind: frozenset(" ".join(roles).split()) for kind, roles in ROLES.items()}

# Plausible names that do not exist -> what Desktop calls the chart.
HINTS = {"stackedColumnChart": "columnChart", "stackedBarChart": "barChart"}


def check_visual(doc, where) -> tuple[str | None, list[str], list[str]]:
    """Return (visualType, role names, problems). The type is None for a group container."""
    if "visualGroup" in doc:
        return None, [], []
    visual = doc.get("visual", {})
    kind = visual.get("visualType")
    roles = list(visual.get("query", {}).get("queryState", {}))
    if kind not in ALLOWED:
        hint = f"; use {HINTS[kind]!r}" if kind in HINTS else ""
        return str(kind), roles, [f"{where}: visualType {kind!r} is not a known built-in visual{hint}"]
    valid = ", ".join(sorted(ALLOWED[kind])) or "none"
    return kind, roles, [f"{where}: visualType {kind!r} has no role {role!r} (valid: {valid})"
                         for role in roles if role not in ALLOWED[kind]]


def main() -> int:
    parser = argparse.ArgumentParser(description="Check visual types and query role names of a PBIR report.")
    parser.add_argument("--report", type=Path, metavar="DIR",
                        help="X.Report folder to check (default: the one in this repo's powerbi folder)")
    report = parser.parse_args().report
    if report is None:
        found = sorted(POWERBI.glob("*.Report"))
        if len(found) != 1:
            parser.error(f"{len(found)} *.Report folders in {POWERBI}; pass --report DIR")
        report = found[0]

    pages = sorted((report / "definition" / "pages").glob("*/page.json"))
    problems, types, used, groups = [], Counter(), defaultdict(Counter), 0
    for path in pages:
        page = json.loads(path.read_text(encoding="utf-8-sig")).get("displayName", path.parent.name)
        for file in sorted(path.parent.glob("visuals/*/visual.json")):
            doc = json.loads(file.read_text(encoding="utf-8-sig"))
            kind, roles, bad = check_visual(doc, f"page {page!r}, visual {doc.get('name', file.parent.name)}")
            problems += bad
            if kind is None:
                groups += 1
            else:
                types[kind] += 1
                used[kind].update(roles)
    if not types:
        problems.append(f"no PBIR visuals found in {report}")

    print(f"Report: {report.name}")
    for kind, n in sorted(types.items()):
        print(f"    {kind} x{n}: " + (", ".join(f"{r} x{c}" for r, c in sorted(used[kind].items())) or "no roles"))
    for problem in problems:
        print(f"FAIL  {problem}")
    print(f"{'FAIL' if problems else 'PASS'}: {len(pages)} pages, {types.total()} visuals, {groups} groups, "
          f"{len(types)} visual types, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
