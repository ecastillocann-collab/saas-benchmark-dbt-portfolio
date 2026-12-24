#!/usr/bin/env python3
"""Write every visual.json of the three report pages from one layout definition.

Deterministic: the same inputs give the same files and names. Page ids, page filters and page
settings are kept; visuals this script does not define are deleted. Standard library only.

    python powerbi/scripts/build_report_pages.py
    python powerbi/scripts/build_plot_background.py   # after changing the scatter's size or axes
"""
import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "powerbi" / "SaaSBenchmark.Report"
PAGES = REPORT / "definition" / "pages"
RESOURCES = REPORT / "StaticResources" / "RegisteredResources"
TMDL = ROOT / "powerbi" / "SaaSBenchmark.SemanticModel" / "definition" / "tables"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.1.0/schema.json"

# ---------------------------------------------------------------------------
# Layout grid (px on a 1920x1080 page)
# ---------------------------------------------------------------------------
LEFT, RIGHT, GAP, PAD = 28, 1892, 16, 20
TOP_Y, TOP_H = 20, 58
KPI_Y, KPI_H, KPI_W = 94, 120, 454
# KPI value boxes. Desktop insets cardVisual content: the 24 pt line starts 20 px below the box top (glyphs at 32 px) and
# 12 px in from each side. A box without room for that clips the number at the bottom and truncates it on the right.
# (height, width beyond the text, pill offset from the box top, caption height); check_layout.py guards the heights.
KPI_CARD, KPI_TEXTBOX = (72, 36, 34, 20), (50, 20, 15, 20)
MAIN_Y, MAIN_B = 222, 1060
HEAD_DY, HEAD_H = 13, 42           # kicker + title
SUB_DY, SUB_H = 55, 22             # subtitle
BODY_DY, BODY_DY_NOSUB = 82, 62    # first content pixel below a header
RULE_DY, FOOT_DY, FOOT_H = 36, 30, 21  # divider and footer, measured up from the panel bottom

# Scatter: fixed axes shared by both layers and by the plot-area image.
X_RANGE, Y_RANGE = (-0.2, 0.9), (-0.3, 1.1)
PLOT_IMAGE = "RuleOf40Zone.png"
PLOT_SIZE = (904, 654)  # estimated plot area of the scatter in px

# ---------------------------------------------------------------------------
# Tokens
# ---------------------------------------------------------------------------
NAVY, BLUE, TEAL, CORAL, AMBER, SLATE = "#0B192C", "#1D4ED8", "#0D9488", "#DC2626", "#D97706", "#64748B"
INK2, BORDER, GRID, SOFT, WHITE = "#475569", "#E2E8F0", "#F1F5F9", "#F8FAFC", "#FFFFFF"
PILL = {"teal": ("#CCFBF1", "#0F766E"), "coral": ("#FEE2E2", "#B91C1C"), "amber": ("#FEF3C7", "#B45309"),
        "blue": ("#DBEAFE", "#1D4ED8"), "slate": ("#F1F5F9", "#475569")}
TIERS = [("Hyperscale & Platform", "Hyperscale", NAVY), ("Large-Cap SaaS", "Large-Cap SaaS", BLUE),
         ("Cloud & Security", "Cloud & Sec", TEAL), ("DevOps & Data Infra", "DevOps & Data", AMBER),
         ("Vertical & Mid-Cap SaaS", "Vertical SaaS", SLATE)]
SEMI = "Segoe UI Semibold"
FONT = "Segoe UI"

# Advance widths (1/1000 em) of Segoe UI for the characters used in KPI values, pills and legends.
_CHARS = "0123456789 #%()+,-./:≥·–●ABCDEFGHIJKLMNOPQRSTUVWXYZ&abcdefghijklmnopqrstuvwxyz"
_BOLD = [575] * 10 + [276, 592, 867, 369, 369, 707, 271, 404, 271, 443, 271, 549, 271, 500, 604,
         703, 641, 624, 737, 532, 520, 711, 766, 317, 445, 649, 511, 957, 790, 758, 614, 758, 653, 561, 586, 723, 667,
         1005, 655, 607, 607, 850, 538, 620, 480, 619, 541, 383, 619, 602, 284, 284, 559, 284, 916, 605, 611, 620,
         619, 398, 440, 389, 605, 542, 797, 552, 538, 479]
WIDTHS = dict(zip(_CHARS, _BOLD, strict=True))


def text_width(text: str, pt: float) -> float:
    """Width in px of bold Segoe UI text; a slight over-estimate for lighter weights."""
    return sum(WIDTHS.get(c, 620) for c in text) / 1000 * pt * 4 / 3


# ---------------------------------------------------------------------------
# PBIR building blocks
# ---------------------------------------------------------------------------
def lit(value):
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, (int, float)):
        text = f"{value}D"
    else:
        text = "'" + value.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": text}}}


def whole(value: int):
    return {"expr": {"Literal": {"Value": f"{value}L"}}}


def color(value):
    return {"solid": {"color": lit(value) if isinstance(value, str) else {"expr": value}}}


def meas(name):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "_Measures"}}, "Property": name}}


def col(ref):
    table, name = ref.split(".")
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def field(ref):
    return col(ref) if "." in ref and re.match(r"(dim|fact|mart)_", ref) else meas(ref)


def query_ref(ref):
    return ref if "Column" in field(ref) else f"_Measures.{ref}"


def props(selector=None, **values):
    """One formatting object entry; plain values become literals, dicts pass through."""
    entry = {"properties": {k: v if isinstance(v, dict) else lit(v) for k, v in values.items()}}
    if selector:
        entry["selector"] = selector
    return entry


def by_id(name):
    return {"id": name}


def by_field(ref):
    return {"metadata": query_ref(ref)}


def per_row(ref=None):
    selector = {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}
    return selector | (by_field(ref) if ref else {})


def bound(text):
    """Title text: a literal string, or {"measure": name}."""
    return {"expr": meas(text["measure"])} if isinstance(text, dict) else lit(text)


def container(title=None, subtitle=None, fill=None, border=None, radius=0, pad=(0, 0, 0, 0), alt=None, **extra):
    """visualContainerObjects. pad is top, right, bottom, left."""
    def heading(h):
        if not h:
            return [props(show=False)]
        return [props(show=True, text=bound(h["text"]), fontColor=color(h.get("color", SLATE)), fontSize=h.get("pt", 9),
                      fontFamily=h.get("font", FONT), bold=h.get("bold", False), titleWrap=h.get("wrap", False),
                      alignment=h.get("align", "left"))]
    out = {
        "title": heading(title),
        "subTitle": heading(subtitle),
        "background": [props(show=True, color=color(fill), transparency=0)] if fill else [props(show=False)],
        "border": [props(show=True, color=color(border or fill), radius=radius)] if border or radius else [props(show=False)],
        "padding": [props(top=pad[0], right=pad[1], bottom=pad[2], left=pad[3])],
        "general": [props(keepLayerOrder=True, **({"altText": alt} if alt else {}))],
    }
    return out | extra


def projection(ref, name=None, active=False):
    out = {"field": field(ref), "queryRef": query_ref(ref), "nativeQueryRef": ref.split(".")[-1] if "Column" in field(ref) else ref}
    if name:
        out["displayName"] = name
    if active:
        out["active"] = True
    return out


def query(roles, sort=None):
    out = {"queryState": {role: {"projections": items} for role, items in roles.items()}}
    if sort:
        ref, direction = sort
        out["sortDefinition"] = {"sort": [{"field": field(ref), "direction": direction}], "isDefaultSort": False}
    return out


def _source(ref):
    f = json.loads(json.dumps(field(ref)))
    entity = next(iter(f.values()))["Expression"]["SourceRef"].pop("Entity")
    next(iter(f.values()))["Expression"]["SourceRef"]["Source"] = "t"
    return f, entity


def filter_in(ref, *values):
    f, entity = _source(ref)
    literals = [[{"Literal": {"Value": f"{v}L" if isinstance(v, int) else "'" + v.replace("'", "''") + "'"}}] for v in values]
    return {"field": field(ref), "type": "Categorical", "howCreated": "User", "filter": {
        "Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
        "Where": [{"Condition": {"In": {"Expressions": [f], "Values": literals}}}]}}


def compare(ref, kind, literal):
    return {"Comparison": {"ComparisonKind": kind, "Left": _source(ref)[0], "Right": {"Literal": {"Value": literal}}}}


def filter_where(ref, condition):
    return {"field": field(ref), "type": "Advanced", "howCreated": "User", "filter": {
        "Version": 2, "From": [{"Name": "t", "Entity": _source(ref)[1], "Type": 0}], "Where": [{"Condition": condition}]}}


def filter_top(ref, by, n):
    f, entity = _source(ref)
    order = {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": by}}
    sub = {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}, {"Name": "m", "Entity": "_Measures", "Type": 0}],
           "Select": [f | {"Name": "field"}], "OrderBy": [{"Direction": 2, "Expression": order}], "Top": n}
    return {"field": field(ref), "type": "TopN", "howCreated": "User", "filter": {
        "Version": 2, "From": [{"Name": "subquery", "Expression": {"Subquery": {"Query": sub}}, "Type": 2},
                               {"Name": "t", "Entity": entity, "Type": 0}],
        "Where": [{"Condition": {"In": {"Expressions": [f], "Table": {"SourceRef": {"Source": "subquery"}}}}}]}}


class Page:
    """Collects visuals in z-order (back to front) and writes them."""

    def __init__(self, page_id):
        self.id, self.visuals = page_id, {}

    def add(self, key, kind, x, y, w, h, objects=None, vco=None, query=None, filters=()):
        name = hashlib.sha1(f"{self.id}/{key}".encode()).hexdigest()[:20]
        assert name not in self.visuals, f"duplicate visual key {key}"
        order = (len(self.visuals) + 1) * 100
        visual = {"visualType": kind}
        if query:
            visual["query"] = query
        if objects:
            visual["objects"] = objects
        visual["visualContainerObjects"] = vco or container()
        visual["drillFilterOtherVisuals"] = True
        doc = {"$schema": SCHEMA, "name": name,
               "position": {"x": x, "y": y, "z": order, "height": h, "width": w, "tabOrder": order}, "visual": visual}
        if filters:
            doc["filterConfig"] = {"filters": [
                {"name": hashlib.sha1(f"{name}/{i}".encode()).hexdigest()[:20], **f} for i, f in enumerate(filters)]}
        self.visuals[name] = doc

    def write(self):
        folder = PAGES / self.id / "visuals"
        for old in folder.iterdir():
            if old.name not in self.visuals:
                shutil.rmtree(old)
        for name, doc in self.visuals.items():
            path = folder / name / "visual.json"
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # -- primitives ----------------------------------------------------------
    def shape(self, key, x, y, w, h, fill=None, vco=None):
        objects = {"shape": [props(tileShape="rectangle")], "outline": [props(show=False)],
                   "fill": [props(show=bool(fill))]}
        if fill:
            objects["fill"].append(props(by_id("default"), fillColor=color(fill), transparency=0))
        self.add(key, "shape", x, y, w, h, objects, vco)

    def panel(self, key, x, y, w, h, title=None, fill=WHITE, border=BORDER, radius=10, pad=(0, 0, 0, 0), subtitle=None):
        self.shape(key, x, y, w, h, vco=container(title, subtitle, fill, border, radius, pad))

    def dynamic(self, key, x, y, w, h, measure, pt=9, color=SLATE, bold=False, align="left"):
        """Measure-driven line of text: a container title on a no-fill shape."""
        self.shape(key, x, y, w, h, vco=container({"text": {"measure": measure}, "pt": pt, "color": color, "bold": bold, "align": align}))

    def text(self, key, x, y, w, h, paragraphs, align="left", **box):
        """paragraphs: lists of (text, pt, color, font) runs."""
        body = [{"textRuns": [{"value": t, "textStyle": {"fontFamily": f, "fontSize": f"{pt:g}pt", "color": c}}
                              for t, pt, c, f in runs], "horizontalTextAlignment": align} for runs in paragraphs]
        self.add(key, "textbox", x, y, w, h, {"general": [{"properties": {"paragraphs": body}}]}, container(**box))

    # -- composites ----------------------------------------------------------
    def topbar(self, badge):
        self.panel("topbar", LEFT, TOP_Y, RIGHT - LEFT, TOP_H)
        self.text("brand-mark", 50, 33, 32, 32, [[("SB", 10, WHITE, SEMI)]], "center", fill=NAVY, radius=7, pad=(6, 0, 0, 0))
        self.text("brand", 94, 31, 540, 42, [
            [("Public Software & SaaS Efficiency Benchmark", 11.5, NAVY, SEMI)],
            [("SEC EDGAR XBRL · FRED 10Y Treasury · BLS Software Employment · dbt + DuckDB Gold Star Schema", 8, SLATE, FONT)]])
        states = [("default", GRID, INK2), ("selected", NAVY, WHITE)]
        self.add("nav", "pageNavigator", 652, 30, 660, 38, {
            "shape": [props(tileShape="rectangleRoundedByPixel", rectangleRoundedCurve=whole(6))],
            "fill": [props(show=True)] + [props(by_id(s), fillColor=color(f)) for s, f, _ in states],
            "text": [props(show=True)] + [props(by_id(s), fontColor=color(c), fontSize=9, fontFamily=SEMI) for s, _, c in states],
            "outline": [props(show=False)],
        }, container(fill=GRID, radius=8, pad=(4, 4, 4, 4), alt="Page navigation"))
        w = round(text_width("● " + badge, 9)) + 28
        self.text("badge", RIGHT - PAD - w, 35, w, 28, [[("● ", 9, TEAL, SEMI), (badge, 9, NAVY, SEMI)]], "center",
                  fill=SOFT, border=BORDER, radius=14, pad=(4, 0, 0, 0))

    def kpi(self, i, accent, kicker, value, shown, pill, pill_shown, tone, line, value_filters=(), pill_filters=None):
        """One KPI card. shown / pill_shown are the expected strings, used only to size the boxes."""
        x = LEFT + i * (KPI_W + GAP)
        key = f"kpi{i + 1}"
        self.panel(f"{key}-accent", x + 1, KPI_Y, KPI_W - 2, 24, fill=accent, border=accent)
        self.panel(key, x, KPI_Y + 3, KPI_W, KPI_H - 3, {"text": kicker, "pt": 8.5, "bold": True}, pad=(11, PAD, 0, PAD))
        inner, y = x + PAD, KPI_Y + 27
        h, extra_w, pill_dy, line_h = KPI_TEXTBOX if value is None else KPI_CARD
        w = round(text_width(shown, 24)) + extra_w
        pill_w = round(text_width(pill_shown, 9)) + 24
        assert w + pill_w <= KPI_W - 2 * PAD, f"{kicker}: value and pill do not fit"
        bg, fg = PILL[tone]
        pill_box = (inner + w, y + pill_dy, pill_w, 22)
        if value is None:  # static attestation, no measure behind it
            self.text(f"{key}-value", inner, y, w, h, [[(shown, 24, NAVY, SEMI)]], pad=(5, 0, 0, 0))
            self.text(f"{key}-pill", *pill_box, [[(pill_shown, 9, fg, SEMI)]], "center", fill=bg, radius=11, pad=(2, 0, 0, 0))
            # Same caption baseline as the cardVisual cards beside it.
            self.text(f"{key}-line", inner, y + KPI_CARD[0], KPI_W - 2 * PAD, line_h, [[(line, 9, SLATE, FONT)]])
            return
        zero = dict(paddingUniform=whole(0))
        self.add(f"{key}-value", "cardVisual", inner, y, w, h, {
            "value": [props(by_id("default"), show=True, fontFamily=FONT, fontSize=24, bold=True, fontColor=color(NAVY),
                            horizontalAlignment="left", labelDisplayUnits=whole(1), textWrap=False)],
            "label": [props(by_id("default"), show=False)],
            "outline": [props(by_id("default"), show=False)],
            "fillCustom": [props(by_id("default"), show=False)],
            "accentBar": [props(by_id("default"), show=False)],
            "cardCalloutArea": [props(show=False, **zero)],
            "layout": [props(alignment="left", cellPadding=whole(0), **zero), props(by_id("default"), **zero)],
        }, container(alt=f"{kicker}: value"), query({"Data": [projection(value)]}), value_filters)
        self.add(f"{key}-pill", "card", *pill_box, {
            "labels": [props(fontSize=9, color=color(fg), fontFamily=SEMI, labelDisplayUnits=1)],
            "categoryLabels": [props(show=False)],
        }, container(fill=bg, radius=11, alt=f"{kicker}: comparison"), query({"Values": [projection(pill)]}),
            value_filters if pill_filters is None else pill_filters)
        self.dynamic(f"{key}-line", inner, y + h, KPI_W - 2 * PAD, line_h, line)

    def frame(self, key, x, y, w, h, kicker, title, subtitle=None, footer=None, footer_right=None, legend=None, tag=None):
        """White panel with header, optional legend or tag on the right, divider and footer.

        Returns the content box (x, y, w, h). Text arguments are strings or {"measure": name}.
        """
        self.panel(key, x, y, w, h)
        inner, iw, corner = x + PAD, w - 2 * PAD, 0
        if legend:
            line = "    ".join(f"● {name}" for name, _ in legend)
            corner = round(text_width(line, 9)) + 8
            runs = [run for i, (name, c) in enumerate(legend) for run in
                    [("● ", 9, c, SEMI), (name + ("    " if i < len(legend) - 1 else ""), 9, INK2, FONT)]]
            self.text(f"{key}-legend", x + w - PAD - corner, y + HEAD_DY, corner, 22, [runs], "right")
        if tag:
            text, tone = tag
            corner = round(text_width(text, 9)) + 24
            self.text(f"{key}-tag", x + w - PAD - corner, y + HEAD_DY, corner, 22, [[(text, 9, PILL[tone][1], SEMI)]], "center",
                      fill=PILL[tone][0], radius=11, pad=(2, 0, 0, 0))
        head_w = iw - corner - (12 if corner else 0)
        assert text_width(title, 12) <= head_w, f"{title}: header too narrow"
        self.text(f"{key}-head", inner, y + HEAD_DY, head_w, HEAD_H,
                  [[(kicker.upper(), 8, SLATE, SEMI)], [(title, 12, NAVY, SEMI)]])
        if isinstance(subtitle, dict):
            self.dynamic(f"{key}-sub", inner, y + SUB_DY, iw, SUB_H, subtitle["measure"])
        elif subtitle:
            self.text(f"{key}-sub", inner, y + SUB_DY, iw, SUB_H, [[(subtitle, 9, SLATE, FONT)]])
        bottom = y + h
        self.shape(f"{key}-rule", inner, bottom - RULE_DY, iw, 2, fill=GRID)
        right_w = 0
        if footer_right:
            shown = footer_right.get("shown", "") if isinstance(footer_right, dict) else footer_right
            right_w = round(text_width(shown, 8)) + 12
            box = (x + w - PAD - right_w, bottom - FOOT_DY, right_w, FOOT_H)
            if isinstance(footer_right, dict):
                self.dynamic(f"{key}-foot-right", *box, footer_right["measure"], 8, align="right")
            else:
                self.text(f"{key}-foot-right", *box, [[(footer_right, 8, SLATE, FONT)]], "right")
        box = (inner, bottom - FOOT_DY, iw - right_w, FOOT_H)
        if isinstance(footer, dict):
            self.dynamic(f"{key}-foot", *box, footer["measure"], 8)
        else:
            self.text(f"{key}-foot", *box, [[(footer, 8, SLATE, FONT)]])
        top = y + (BODY_DY if subtitle else BODY_DY_NOSUB)
        return x + 12, top, w - 24, bottom - RULE_DY - 6 - top


# ---------------------------------------------------------------------------
# Chart formatting shared by the pages
# ---------------------------------------------------------------------------
def axis(title=None, show_grid=True, ink=SLATE, **extra):
    out = dict(show=True, fontSize=9, labelColor=color(ink), showAxisTitle=bool(title), gridlineShow=show_grid)
    if title:
        out |= dict(titleText=title, titleFontSize=9, titleColor=color(INK2 if ink == SLATE else ink))
    if show_grid:
        out |= dict(gridlineColor=color(GRID), gridlineStyle="solid", gridlineThickness=1)
    return props(**out, **extra)


def series_colors(pairs):
    return [props(by_field(ref), fill=color(c)) for ref, c in pairs]


def zero_line(key, style="solid"):
    return props(by_id(key), show=True, value=0, lineColor=color("#CBD5E1"), style=style, transparency=0, width=1)


def table(page, key, box, columns, sort, filters, row_color, padding, alt, emphasis):
    """columns: (field, header, width, kind) with kind image | text | number | (number, color)."""
    x, y, w, h = box
    total = sum(c[2] for c in columns)
    assert total <= w - 8, f"{key}: columns need {total}px, table has {w}px"
    objects = {
        "grid": [props(gridVertical=False, gridHorizontal=True, gridHorizontalColor=color(GRID), gridHorizontalWeight=1,
                       rowPadding=padding, outlineColor=color(BORDER), imageHeight=36, imageWidth=120)],
        "columnHeaders": [props(fontColor=color(SLATE), backColor=color(WHITE), fontSize=8.5, fontFamily=SEMI, bold=True,
                                autoSizeColumnWidth=False, wordWrap=False)],
        "values": [props(fontColorPrimary=color(NAVY), fontColorSecondary=color(NAVY), backColorPrimary=color(WHITE),
                         backColorSecondary=color(WHITE), fontSize=9.5, wordWrap=False)],
        "total": [props(totals=False)],
        "columnWidth": [props(by_field(ref), value=width) for ref, _, width, _ in columns],
        "columnFormatting": [],
    }
    for ref, _, _, kind in columns:
        objects["values"].append(props(per_row(ref), backColor=color(meas(row_color))))
        if kind == "image":
            continue
        if kind == "text":  # ranks are numeric, which Desktop would right-align
            objects["columnFormatting"].append(props(by_field(ref), alignment="Left", styleHeader=True, styleValues=True))
            continue
        objects["columnFormatting"].append(props(by_field(ref), alignment="Right", styleHeader=True, styleValues=True))
        _, ink = kind
        if ink == "sign":  # red when negative
            cases = [{"Condition": {"Comparison": {"ComparisonKind": 3, "Left": meas(ref), "Right": {"Literal": {"Value": "0D"}}}},
                      "Value": {"Literal": {"Value": f"'{CORAL}'"}}}]
            objects["values"].append(props(per_row(ref), fontColor=color({"Conditional": {"Cases": cases}})))
        elif ink != NAVY:
            objects["columnFormatting"][-1]["properties"] |= {"fontColor": color(ink)}
    objects["values"].append(props(by_field(emphasis), bold=True))
    page.add(key, "tableEx", x, y, w, h, objects, container(alt=alt),
             query({"Values": [projection(ref, header) for ref, header, _, _ in columns]}, sort), filters)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def page_1():
    p = Page("594e4d4528fa7ae1973e")
    p.topbar("2026Q3 Complete · 49 / 49 US-GAAP Peers")
    shop = [filter_in("dim_company.ticker", "SHOP")]
    p.kpi(0, BLUE, "PEER MEDIAN RULE OF 40 (OPINC)", "Peer Median Rule of 40 (OpInc)", "29.84%",
          "Pill Median FCF Basis", "FCF 41.76%", "blue", "Median Rule of 40 Callout")
    p.kpi(1, TEAL, "RULE OF 40 PASS RATE (≥ 40%)", "Rule of 40 Pass Rate % (OpInc)", "30.6%",
          "Pill Pass Count", "15 / 49 OpInc", "teal", "Pass Rate Callout")
    p.kpi(2, NAVY, "TOP EFFICIENCY LEADER (2026Q3)", "Rule of 40 Headline", "PLTR · 142.76%",
          "Pill Rule of 40 Runner-Up", "#2 APP 133.72%", "slate", "Top Leader Callout",
          [filter_in("mart_saas_efficiency_scorecard.peer_rank_rule_of_40", 1)], ())
    p.kpi(3, AMBER, "CANADIAN LARGE-CAP BENCHMARK", "Rule of 40 Headline", "SHOP · 46.76%",
          "Pill Peer Rank", "Rank #11 / 49", "amber", "SHOP Benchmark Callout", shop)

    left_w = 1022
    x, y, w, h = p.frame(
        "scatter", LEFT, MAIN_Y, left_w, MAIN_B - MAIN_Y, "Cross-sectional efficiency map · 2026Q3 · 49 peers",
        "YoY Revenue Growth vs. GAAP Operating Margin",
        "Peers above the teal diagonal satisfy Rule of 40 (GAAP OpInc basis); ORCL flagged for CapEx-driven FCF divergence",
        "Source: mart_saas_efficiency_scorecard, fact_financials_quarterly · 2026Q3 complete (49 / 49 peers; 2026Q4 has ORCL only)",
        {"measure": "Scatter Footer Medians", "shown": "Med Growth: 17.53% · Med OpM: 12.58%"},
        legend=[(short, c) for _, short, c in TIERS])

    def layer(ink):
        """Everything that affects plot geometry. Both layers must use exactly this."""
        common = dict(show_grid=False, ink=ink, labelPrecision=whole(0), roundRange=False)
        return {
            "categoryAxis": [axis("GAAP Operating Margin (%)", start=X_RANGE[0], end=X_RANGE[1], **common)],
            "valueAxis": [axis("YoY Revenue Growth (%)", start=Y_RANGE[0], end=Y_RANGE[1], **common)],
            "legend": [props(show=False)],
        }

    xy = {"X": [projection("GAAP Operating Margin %")], "Y": [projection("YoY Revenue Growth %")]}
    back = layer(WHITE)
    for name in ("categoryAxis", "valueAxis"):  # gridlines take no space, so only the back layer draws them
        back[name][0]["properties"] |= axis()["properties"] | back[name][0]["properties"] | {"gridlineShow": lit(True)}
    p.add("scatter-back", "scatterChart", x, y, w, h, back | {
        "bubbles": [props(bubbleSize=whole(20), preventOverflow=False)],
        "markers": [props(transparency=78, borderShow=False)],
        "dataPoint": [props(per_row(), fill=color(meas("Scatter Halo Color")))],
        "categoryLabels": [props(show=True, color=color(NAVY), fontSize=9, fontFamily=SEMI, enableBackground=True,
                                 backgroundColor=color(WHITE), backgroundTransparency=0)],
        "xAxisReferenceLine": [zero_line("1", "dashed")],
        "y1AxisReferenceLine": [zero_line("2", "dashed")],
        "plotArea": [props(fit="Stretch", transparency=0, image={"image": {
            "name": lit(PLOT_IMAGE),
            "url": {"expr": {"ResourcePackageItem": {"PackageName": "RegisteredResources", "PackageType": 1, "ItemName": PLOT_IMAGE}}},
            "scaling": lit("Fit")}})],
    }, container(alt="Rule of 40 zone and labels for PLTR, APP, MSFT, ORCL, FTNT, DOCN and SHOP", visualTooltip=[props(show=False)]),
        query({"Category": [projection("dim_company.scatter_callout", "Peer", True)], **xy}),
        [filter_in("dim_company.ticker", "PLTR", "APP", "MSFT", "ORCL", "FTNT", "DOCN", "SHOP")])
    tier_fill = [props({"data": [{"scopeId": {"Comparison": {
        "ComparisonKind": 0, "Left": col("dim_company.peer_tier"), "Right": {"Literal": {"Value": f"'{tier}'"}}}}}]}, fill=color(c))
        for tier, _, c in TIERS]
    p.add("scatter-front", "scatterChart", x, y, w, h, layer(SLATE) | {
        "bubbles": [props(bubbleSize=whole(-10), preventOverflow=False)],
        "categoryLabels": [props(show=False)],
        "dataPoint": tier_fill,
    }, container(alt="Scatter of 49 peers: GAAP operating margin against revenue growth, colored by peer tier"),
        query({"Category": [projection("dim_company.ticker", "Ticker", True)], "Series": [projection("dim_company.peer_tier", "Tier", True)],
               **xy, "Tooltips": [projection(m) for m in ("Rule of 40 (OpInc)", "Rule of 40 (FCF)", "FCF Margin %", "SBC % of Revenue")]}))
    p.dynamic("scatter-zone", x + w - 360, y + 16, 336, 22, "Rule of 40 Zone Label", 9, "#0F766E", True, "right")

    rx = LEFT + left_w + GAP
    box = p.frame("leaders", rx, MAIN_Y, RIGHT - rx, MAIN_B - MAIN_Y, "Top-quartile efficiency leaderboard · 2026Q3",
                  "Top 13 Rule of 40 Leaders (GAAP Operating Income Basis)", {"measure": "Leaderboard Subtitle"},
                  {"measure": "Leaderboard Footnote"}, "Sources: scorecard mart, quarterly financials fact")
    rank = "Peer Rank (Rule of 40)"
    table(p, "leaders-table", box, [
        (rank, "Rank", 46, "text"),
        ("dim_company.peer_cell_svg", "Peer", 132, "image"),
        ("dim_company.tier_pill_svg", "Tier", 130, "image"),
        ("YoY Revenue Growth %", "YoY Gr.", 70, ("number", INK2)),
        ("GAAP Operating Margin %", "OpM", 70, ("number", INK2)),
        ("FCF Margin %", "FCFM", 70, ("number", "sign")),
        ("Rule of 40 Bar (SVG)", " ", 128, "image"),
        ("Rule of 40 (OpInc)", "R40 (OpInc)", 78, ("number", NAVY)),
        ("Rule of 40 (FCF)", "R40 (FCF)", 70, ("number", INK2)),
    ], (rank, "Ascending"), [filter_where(rank, compare(rank, 4, "13L"))], "Leaderboard Row Highlight", 6,
        "Table of the 13 highest ranked peers", "Rule of 40 (OpInc)")
    return p


def page_2(facts):
    p = Page("65a78cb1dc1676738d3f")
    p.topbar(f"Macro Cycle · {facts['scored']:,} Scored Peer-Quarters since 2019Q1")
    p.kpi(0, CORAL, "MEDIAN YOY GROWTH SHIFT", "Rate-Regime Growth Delta (pp)", "-13.00 pp",
          "Pill Growth Shift", "Compression", "coral", "Growth Shift Callout")
    p.kpi(1, TEAL, "MEDIAN GAAP OP MARGIN SHIFT", "Rate-Regime GAAP OpM Delta (pp)", "+8.89 pp",
          "Pill OpM Shift", "Expansion", "teal", "OpM Shift Callout")
    p.kpi(2, BLUE, "MEDIAN FCF MARGIN SHIFT", "Rate-Regime FCF Margin Delta (pp)", "+6.10 pp",
          "Pill FCFM Shift", "Cash Discipline", "blue", "FCFM Shift Callout")
    p.kpi(3, NAVY, "BLS SOFTWARE EMPLOYMENT YOY · HIGHER-FOR-LONGER MEDIAN", "Higher-for-Longer Median Software Emp YoY %", "+1.10%",
          "Pill Software Emp", "Down from +11.84%", "slate", "Software Emp Callout")

    growth, opm, fcfm, r40 = ("Peer Median YoY Growth %", "Peer Median GAAP Op Margin %", "Peer Median FCF Margin %",
                              "Peer Median Rule of 40 (OpInc)")
    dgs10 = "Quarterly 10Y Treasury Yield %"
    x, y, w, h = p.frame(
        "timeline", LEFT, MAIN_Y, RIGHT - LEFT, 452, "Structural rotation · growth-at-all-costs to operating discipline",
        "Quarterly Peer Median Growth, GAAP OpM & FCFM Overlaid with FRED 10Y Treasury Yield (2019Q1–2026Q3)", None,
        "Sources: mart_saas_efficiency_scorecard (peer medians, left axis) · dim_fiscal_period (FRED DGS10 quarter average, right axis)",
        "2026Q4 not shown: ORCL is the only filer",
        legend=[("Median YoY Growth (L)", BLUE), ("Median FCF Margin (L)", TEAL), ("Median GAAP OpM (L)", NAVY), ("FRED 10Y DGS10 (R, dashed)", AMBER)])
    quarter = "dim_fiscal_period.quarter_start_date"
    window = {"And": {"Left": compare(quarter, 2, "datetime'2019-01-01T00:00:00'"),
                      "Right": compare(quarter, 3, "datetime'2026-10-01T00:00:00'")}}
    lines = [(growth, "Median YoY Growth", BLUE), (fcfm, "Median FCF Margin", TEAL), (opm, "Median GAAP OpM", NAVY)]
    p.add("timeline-chart", "lineChart", x, y, w, h, {
        "categoryAxis": [axis(show_grid=False)],
        "valueAxis": [axis(start=-0.1, end=0.4, labelPrecision=whole(0))],
        "y2Axis": [props(show=True, secShowAxisTitle=False, secStart=0, secEnd=0.06, secFontSize=9, secLabelColor=color("#B45309"),
                         secLabelPrecision=whole(1))],
        "legend": [props(show=False)],
        "dataPoint": series_colors([(ref, c) for ref, _, c in lines] + [(dgs10, AMBER)]),
        "lineStyles": [props(strokeWidth=3, showMarker=False), props(by_field(dgs10), lineStyle="dashed", strokeWidth=2)],
        "y1AxisReferenceLine": [zero_line("1")],
    }, container(alt="Line chart of quarterly peer medians with the 10-year Treasury yield on a secondary axis"),
        query({"Category": [projection("dim_fiscal_period.calendar_quarter_key", active=True)],
               "Y": [projection(ref, name) for ref, name, _ in lines], "Y2": [projection(dgs10, "FRED 10Y yield (right axis)")]},
              ("dim_fiscal_period.calendar_quarter_key", "Ascending")), [filter_where(quarter, window)])

    half = (RIGHT - LEFT - GAP) // 2
    low_y = MAIN_Y + 452 + GAP
    bars = [(growth, "YoY Growth", BLUE), (opm, "GAAP OpM", NAVY), (fcfm, "FCF Margin", TEAL), (r40, "Rule of 40 (OpInc)", AMBER)]
    x, y, w, h = p.frame(
        "regimes", LEFT, low_y, half, MAIN_B - low_y, "Regime medians · 10Y yield, low to high", "SaaS Efficiency Metrics Across Treasury Yield Regimes", None,
        "Source: mart_saas_efficiency_scorecard · regime set by the FRED DGS10 quarter average",
        f"{facts['scored']:,} scored peer-quarters", legend=[(name, c) for _, name, c in bars])
    p.add("regimes-chart", "clusteredColumnChart", x, y, w, h, {
        "categoryAxis": [axis(show_grid=False, ink=NAVY, innerPadding=whole(25))],
        "valueAxis": [axis(labelPrecision=whole(0))],
        "legend": [props(show=False)],
        "dataPoint": series_colors([(ref, c) for ref, _, c in bars]),
        "labels": [props(show=True, fontSize=9, color=color(NAVY), labelDisplayUnits=whole(1), labelPrecision=whole(1))],
    }, container(alt="Clustered columns of peer medians for each rate regime"),
        query({"Category": [projection("dim_fiscal_period.rate_regime", active=True)], "Y": [projection(ref, name) for ref, name, _ in bars],
               "Tooltips": [projection(dgs10)]}, (dgs10, "Ascending")))

    x, y, w, h = p.frame(
        "employment", LEFT + half + GAP, low_y, half, MAIN_B - low_y, "Labor market synchronization · BLS CES5051320001",
        "US Software Publishers Employment YoY % (2019–2026)", None,
        "Source: fact_macro_monthly · BLS series CES5051320001, YoY % change in monthly employment", f"Latest month: {facts['emp_last']}",
        tag=("Monthly Series · BLS", "slate"))
    month, emp = "dim_macro_month.month_date", "BLS Software Emp YoY %"
    p.add("employment-chart", "lineChart", x, y, w, h, {
        "categoryAxis": [axis(show_grid=False, axisType="Scalar")],
        "valueAxis": [axis(labelPrecision=whole(0))],
        "legend": [props(show=False)],
        "dataPoint": series_colors([(emp, BLUE)]),
        "lineStyles": [props(strokeWidth=3, showMarker=False)],
        "y1AxisReferenceLine": [zero_line("1")],
    }, container(alt="Line chart of monthly software publishers employment growth"),
        query({"Category": [projection(month, active=True)], "Y": [projection(emp)]}, (month, "Ascending")),
        [filter_where(month, compare(month, 2, "datetime'2019-01-01T00:00:00'"))])
    return p


def page_3(facts):
    p = Page("d04176dde487f5ee6fe4")
    p.topbar("TTM 2025Q4–2026Q3 · Margin Quality & Governance Audit")
    q3 = filter_in("dim_fiscal_period.calendar_quarter_key", "2026Q3")
    sbc, ttm_sbc = "SBC % of Revenue", "TTM Median SBC % of Revenue"
    p.kpi(0, CORAL, "CLOUD & SECURITY SBC DRAG (TTM MEDIAN)", ttm_sbc, "21.42%", "Pill SBC Tier Position", "Highest Tier", "coral",
          "Cloud & Security Callout", [filter_in("dim_company.peer_tier", "Cloud & Security")])
    p.kpi(1, TEAL, "HYPERSCALE & PLATFORM SBC (TTM MEDIAN)", ttm_sbc, "8.89%", "Pill SBC Tier Position", "Lowest Dilution", "teal",
          "Hyperscale & Platform Callout", [filter_in("dim_company.peer_tier", "Hyperscale & Platform")])
    p.kpi(2, AMBER, "PEAK SBC OUTLIER (2026Q3)", "Peer SBC Headline", "GTLB · 26.29%", "Pill SBC Runner-Up", "#2 SNOW 25.31%", "amber",
          "Peak SBC Callout", [q3, filter_top("dim_company.ticker", sbc, 1)], [q3])
    p.kpi(3, NAVY, "DBT & WAREHOUSE QUALITY GATE", None, f"{BUILD} PASS".replace("/", " / "), None, f"{PYTEST} pytest", "teal",
          f"{facts['models']} models · {facts['snapshots']} SCD2 snapshots · {DBT_TESTS} dbt tests · {FRESHNESS} freshness")

    left_w, top_h = 988, 552
    metrics = [("TTM Median GAAP Op Margin %", "GAAP OpM", NAVY), (ttm_sbc, "SBC % of Revenue", CORAL),
               ("TTM Median Ex-SBC Op Margin %", "Ex-SBC OpM", BLUE), ("TTM Median FCF Margin %", "FCF Margin", TEAL)]
    x, y, w, h = p.frame(
        "tiers", LEFT, MAIN_Y, left_w, top_h, "Peer-tier equity dilution wedge · TTM 2025Q4–2026Q3",
        "GAAP Operating Margin vs. SBC % Drag, Ex-SBC & FCF", None,
        "Source: mart_saas_efficiency_scorecard · peer-tier medians, tiers sorted by SBC % of revenue",
        f"{facts['ttm']} company-quarters", legend=[(name, c) for _, name, c in metrics])
    p.add("tiers-chart", "clusteredBarChart", x, y, w, h, {
        "categoryAxis": [axis(show_grid=False, ink=NAVY, innerPadding=whole(25))],
        "valueAxis": [axis(labelPrecision=whole(0))],
        "legend": [props(show=False)],
        "dataPoint": series_colors([(ref, c) for ref, _, c in metrics]),
        "labels": [props(show=True, fontSize=9, color=color(NAVY), labelDisplayUnits=whole(1), labelPrecision=whole(1))],
    }, container(alt="Clustered bars of four median margin metrics for each peer tier"),
        query({"Category": [projection("dim_company.peer_tier", "Tier", True)], "Y": [projection(ref, name) for ref, name, _ in metrics]},
              (ttm_sbc, "Descending")))

    gy = MAIN_Y + top_h + GAP
    x, y, w, h = p.frame(
        "governance", LEFT, gy, left_w, MAIN_B - gy, "Warehouse lineage & analytical governance",
        "Verified Data Contract & FP&A Recommendation", None,
        f"Build, freshness and test results verified {VERIFIED} · object counts read from the repo", "49 / 49 US-GAAP peers",
        tag=(f"{BUILD} dbt build · {FRESHNESS} freshness · {PYTEST} pytest", "teal"))
    cards = [
        ("BRONZE · RAW SOURCES", "SEC XBRL · FRED · BLS", "49 US-GAAP peers · SHA-256 manifest · rate-limited ingest"),
        ("SILVER · DBT CORE + DUCKDB", f"{facts['models']} Models · {DBT_TESTS} Tests", "SCD2 dim_company · 3M standalone derivation · fiscal alignment"),
        ("GOLD · PBIP STAR SCHEMA", f"{facts['tables']} Tables · {facts['measures']} DAX Measures",
         f"{facts['analytical']} analytical, {facts['measures'] - facts['analytical']} report support · {facts['rows']:,} company-quarters"),
    ]
    inner, iw, mini_h = LEFT + PAD, left_w - 2 * PAD, 86
    mini_w = (iw - 2 * 12) // 3
    for i, (kicker, headline, detail) in enumerate(cards):
        p.text(f"mini{i + 1}", inner + i * (mini_w + 12), y, mini_w, mini_h,
               [[(kicker, 8, SLATE, SEMI)], [(headline, 10.5, NAVY, SEMI)], [(detail, 8.5, INK2, FONT)]],
               fill=SOFT, border=BORDER, radius=8, pad=(8, 12, 4, 14))
    ty = y + mini_h + 10
    p.panel("takeaway", inner, ty, iw, y + h - ty, {"text": "Operational takeaway", "color": NAVY, "bold": True}, "#FFFBEB", "#FFFBEB", 6,
            (7, 14, 4, 16), {"text": {"measure": "Operational Takeaway"}, "color": "#334155", "wrap": True})
    p.shape("takeaway-bar", inner, ty, 4, y + h - ty, fill=AMBER)

    rx = LEFT + left_w + GAP
    box = p.frame("outliers", rx, MAIN_Y, RIGHT - rx, MAIN_B - MAIN_Y, "Highest equity-dilution outliers · 2026Q3",
                  "Top 10 Highest SBC % of Revenue Peers", {"measure": "SBC Table Subtitle"},
                  "Source: fact_financials_quarterly, mart_saas_efficiency_scorecard · 2026Q3", "49 / 49 US-GAAP peers")
    table(p, "outliers-table", box, [
        ("SBC Rank", "Rank", 46, "text"),
        ("dim_company.peer_cell_svg", "Peer", 132, "image"),
        ("dim_company.tier_pill_svg", "Tier", 130, "image"),
        ("SBC Bar (SVG)", " ", 128, "image"),
        (sbc, "SBC % Rev", 76, ("number", "#B91C1C")),
        ("GAAP Operating Margin %", "GAAP OpM", 80, ("number", "sign")),
        ("Ex-SBC Operating Margin %", "Ex-SBC", 76, ("number", BLUE)),
        ("FCF Margin %", "FCFM", 76, ("number", "sign")),
        ("Rule of 40 (OpInc)", "R40 (OpInc)", 82, ("number", INK2)),
    ], (sbc, "Descending"), [q3, filter_top("dim_company.ticker", sbc, 10)], "SBC Row Highlight", 13,
        "Table of the ten peers with the highest SBC share of revenue", sbc)
    return p


# Results of the last full pipeline run (README, "Verified Live Run Metrics"). Not derivable from the model.
VERIFIED, BUILD, FRESHNESS, PYTEST, DBT_TESTS = "Dec 22, 2026", "58/58", "5/5", "21/21", 42


def repo_facts():
    """Counts quoted in report text, read from the repo so they cannot go stale silently."""
    with open(ROOT / "data/gold/mart_saas_efficiency_scorecard.csv", newline="", encoding="utf-8") as f:
        mart = list(csv.DictReader(f))
    with open(ROOT / "data/gold/fact_macro_monthly.csv", newline="", encoding="utf-8") as f:
        months = [r["month_key"] for r in csv.DictReader(f) if r["software_emp_yoy_pct"]]
    folders = re.findall(r"\tmeasure .*?\t\tdisplayFolder: ([^\n]+)", (TMDL / "_Measures.tmdl").read_text(encoding="utf-8"), re.S)
    dbt = ROOT / "dbt_project"
    facts = {
        "scored": sum(1 for r in mart if r["revenue_yoy_growth_pct"] and r["calendar_quarter_key"] >= "2019Q1"),
        "ttm": sum(1 for r in mart if "2025Q4" <= r["calendar_quarter_key"] <= "2026Q3"),
        "rows": len(mart), "emp_last": max(months), "measures": len(folders),
        "analytical": sum(f != "Report Support" for f in folders),
        "tables": len(list((ROOT / "data/gold").glob("*.csv"))),
        "models": len(list(dbt.glob("models/**/*.sql"))), "snapshots": len(list(dbt.glob("snapshots/*.sql"))),
    }
    done, total = BUILD.split("/")
    assert done == total == str(facts["models"] + facts["snapshots"] + DBT_TESTS), "dbt build count is out of date"
    return facts


def register_image():
    path = REPORT / "definition" / "report.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    package = next(p for p in doc["resourcePackages"] if p["name"] == "RegisteredResources")
    package["items"] = [i for i in package["items"] if i["type"] != "Image"] + [{"name": PLOT_IMAGE, "path": PLOT_IMAGE, "type": "Image"}]
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    facts = repo_facts()
    for page in (page_1(), page_2(facts), page_3(facts)):
        page.write()
        print(f"{page.id}: {len(page.visuals)} visuals")
    register_image()
    return 0


if __name__ == "__main__":
    sys.exit(main())
