#!/usr/bin/env python3
"""Check that text in the PBIR report is not clipped or covered in Power BI Desktop.

Three rules, per page:

1. overlap  Text-bearing visuals (textbox, card, cardVisual, shapes with a title or subtitle) must
            not overlap. Layering allowances are those of check_bindings.check_layers, which is
            reused here. Touching edges are not an overlap.
2. height   A text visual must be tall enough for its font. The required height is

                inset + 1.38 x font px (summed over paragraphs)      font px = pt x 4/3

            1.38 em is one line from its top to the bottom of the descenders: about 0.38 em of
            leading above the glyphs (12 px at 24 pt) plus 1 em for the glyphs with descenders.
            inset is the space Desktop leaves above the first line, measured in a Desktop export:

                cardVisual          20 px, even with every padding set to 0 (24 pt glyphs start
                                    32 px below the box top: 20 + 12)
                textbox, shape      the container's top padding (24 pt glyphs start 17 px below
                                    the top of a textbox with padding 5: 5 + 12)
                card                0 px (9 pt in a 22 px box is not clipped)

            At 24 pt a cardVisual needs 65 px and a textbox with padding 5 needs 50 px. A plain
            "1.5 x font px" rule would accept a 50 px cardVisual, which Desktop clips.
            Wrapped lines are not modelled: every paragraph counts as one line.
3. caption  Text sharing horizontal span with a KPI value (cardVisual, or textbox of 18 pt or
            more) must not start between the value's top and bottom edges.

Text width is not checked: values come from measures, so their text is not in the report files.
Standard library only. Exits 1 if there are findings.

    python powerbi/scripts/check_layout.py [REPORT_DIR]
"""
import json
import math
import sys
from pathlib import Path

import check_bindings
from check_bindings import shown

LINE_EM = 1.38
CARD_VISUAL_INSET = 20
VALUE_PT = 18


def number(prop) -> float:
    """12D, 12L or '12pt' as a float."""
    text = prop if isinstance(prop, str) else prop["expr"]["Literal"]["Value"]
    return float(text.strip("'").removesuffix("pt").rstrip("DL"))


def font_sizes(visual) -> list[float]:
    """Font size in pt of each line of text; empty if the visual bears no text."""
    kind, objects = visual["visualType"], visual.get("objects", {})
    if kind == "textbox":
        paragraphs = objects["general"][0]["properties"]["paragraphs"]
        return [max(number(run["textStyle"]["fontSize"]) for run in p["textRuns"]) for p in paragraphs]
    if kind in ("card", "cardVisual"):
        entries = objects.get("labels" if kind == "card" else "value", [])
        return [max(number(e["properties"]["fontSize"]) for e in entries if "fontSize" in e["properties"])]
    if kind == "shape":
        return [number(h["fontSize"]) for h in (shown(visual, "title"), shown(visual, "subTitle")) if h]
    return []


def top_inset(visual) -> float:
    kind = visual["visualType"]
    if kind == "cardVisual":
        return CARD_VISUAL_INSET
    if kind == "card":
        return 0
    padding = visual.get("visualContainerObjects", {}).get("padding", [])
    return number(padding[0]["properties"]["top"]) if padding else 0


def check_page(name, docs) -> list[str]:
    texts = []
    for doc in docs:
        if sizes := font_sizes(doc["visual"]):
            texts.append((doc, f"{name} / {doc['name']} ({doc['visual']['visualType']})", sizes))

    check_bindings.errors.clear()
    check_bindings.check_layers([(doc, where) for doc, where, _ in texts])
    found = list(check_bindings.errors)

    for doc, where, sizes in texts:
        visual, pos = doc["visual"], doc["position"]
        need = math.ceil(top_inset(visual) + LINE_EM * sum(sizes) * 4 / 3)
        if pos["height"] < need:
            alt = visual["visualContainerObjects"]["general"][0]["properties"].get("altText")
            label = f" [{alt['expr']['Literal']['Value'].strip(chr(39))}]" if alt else ""
            found.append(f"height: {where}{label} is {pos['height']} px high, "
                         f"{'+'.join(f'{s:g}' for s in sizes)} pt text needs {need} px")

        if visual["visualType"] != "cardVisual" and not (visual["visualType"] == "textbox" and max(sizes) >= VALUE_PT):
            continue
        bottom = pos["y"] + pos["height"]
        for other, where_other, _ in texts:
            o = other["position"]
            if (other is not doc and pos["y"] <= o["y"] < bottom
                    and o["x"] < pos["x"] + pos["width"] and pos["x"] < o["x"] + o["width"]):
                found.append(f"caption: {where_other} starts at y={o['y']}, above the bottom (y={bottom}) of {where}")
    return found


def main() -> int:
    report = Path(sys.argv[1]) if len(sys.argv) > 1 else check_bindings.REPORT
    pages = sorted((report / "definition" / "pages").glob("*/page.json"))
    if not pages:
        print(f"FAIL  no pages in {report}")
        return 1
    found, total = [], 0
    for path in pages:
        docs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(path.parent.glob("visuals/*/visual.json"))]
        total += len(docs)
        found += check_page(json.loads(path.read_text(encoding="utf-8"))["displayName"], docs)
    for finding in found:
        print(f"FAIL  {finding}")
    print(f"{'FAIL' if found else 'PASS'}: {len(pages)} pages, {total} visuals checked, {len(found)} findings")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
