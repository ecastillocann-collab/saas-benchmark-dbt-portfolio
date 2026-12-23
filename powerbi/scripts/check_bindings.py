#!/usr/bin/env python3
"""Check that the PBIR report only uses fields that exist in the TMDL model.

Covers field references (projections, sorts, filters, formatting expressions),
queryRefs, formatting selectors, names, page bounds, overlaps, registered images, leftover
legacy report.json, DAX references in measures and calculated columns, and that _Measures.tmdl
and Measures.dax agree. Standard library only.

Overlaps: visuals that carry data or text must not collide. The only layering accepted is a
filled shape that fully contains what sits on it, a pair of scatter charts at exactly the same
position, and an unfilled text shape that lies fully inside a scatter chart. Shapes without
text are decoration. Every z value on a page must be unique.

    python powerbi/scripts/check_bindings.py
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "SaaSBenchmark.Report"
TABLES = ROOT / "SaaSBenchmark.SemanticModel" / "definition" / "tables"

errors: list[str] = []


def parse_model():
    """Return ({table: {"Column", "Measure": names}}, {measure: DAX}, {(table, calc column): DAX}, lineage tags)."""
    model, dax, calc, tags = {}, {}, {}, []
    for path in sorted(TABLES.glob("*.tmdl")):
        table = current = None
        target = dax
        for line in path.read_text(encoding="utf-8").splitlines():
            if m := re.match(r"table (?:'(.+)'|(\S+))$", line):
                table = m[1] or m[2]
                model[table] = {"Column": [], "Measure": []}
            elif m := re.match(r"\t(column|measure) (?:'((?:[^']|'')+)'|([^\s=]+))\s*(?:=\s*(.*))?$", line):
                name = (m[2] or m[3]).replace("''", "'")
                model[table][m[1].capitalize()].append(name)
                current = None
                if m[1] == "measure" or m[4] is not None:
                    target, current = (dax, name) if m[1] == "measure" else (calc, (table, name))
                    target[current] = m[4] or ""
            elif re.match(r"\t\S", line):
                current = None
            elif current and line.startswith("\t\t\t"):
                target[current] += "\n" + line
            if m := re.match(r"\s*lineageTag: (\S+)", line):
                tags.append(m[1])
    return model, dax, calc, tags


def squash(expr: str) -> str:
    return re.sub(r"\s+", "", expr)


def check_model(model, dax, calc, tags):
    for kind, items in (("lineageTag", tags), ("measure", [n for t in model.values() for n in t["Measure"]])):
        errors.extend(f"model: duplicate {kind} {k}" for k, n in Counter(items).items() if n > 1)

    text = (ROOT / "Measures.dax").read_text(encoding="utf-8")
    text = "\n".join(l for l in text.splitlines() if not l.startswith("//"))
    exported = dict(re.findall(r"DEFINE MEASURE _Measures\['(.+?)'\] =\n(.*?)(?=\nDEFINE MEASURE|\Z)", text, re.S))
    for name in sorted(dax.keys() | exported.keys()):
        if squash(dax.get(name, "")) != squash(exported.get(name, "")):
            errors.append(f"model: '{name}' differs between _Measures.tmdl and Measures.dax")

    for name, expr in (dax | calc).items():
        local = set(re.findall(r'"(@\w+)"', expr))  # columns the expression adds itself, e.g. "@sbc"
        code = re.sub(r'"[^"]*"', '""', expr)  # ignore string literals
        for table, field in re.findall(r"(\w+)?\[([^\]]+)\]", code):
            found = field in model.get(table, {}).get("Column", []) if table else field in dax
            if not found and (table or field not in local):
                errors.append(f"model: '{name}' references unknown {table}[{field}]")


def check_refs(node, model, where, aliases=None):
    """Recursively check every Column/Measure expression; return how many were seen."""
    seen = 0
    if isinstance(node, dict):
        if isinstance(node.get("From"), list):  # a query scope: Source aliases -> entities
            aliases = {f["Name"]: f.get("Entity") for f in node["From"]}
        for kind in ("Column", "Measure"):
            ref = node.get(kind)
            if isinstance(ref, dict) and "Property" in ref:
                seen += 1
                src = ref["Expression"]["SourceRef"]
                entity = src.get("Entity") or (aliases or {}).get(src.get("Source"))
                if entity not in model:
                    errors.append(f"{where}: unknown table {src}")
                elif ref["Property"] not in model[entity][kind]:
                    errors.append(f"{where}: no {kind.lower()} {entity}[{ref['Property']}]")
        for value in node.values():
            seen += check_refs(value, model, where, aliases)
    elif isinstance(node, list):
        for value in node:
            seen += check_refs(value, model, where, aliases)
    return seen


def metadata_selectors(node):
    if isinstance(node, dict):
        if isinstance(node.get("selector"), dict) and "metadata" in node["selector"]:
            yield node["selector"]["metadata"]
        for value in node.values():
            yield from metadata_selectors(value)
    elif isinstance(node, list):
        for value in node:
            yield from metadata_selectors(value)


def check_visual(path, page, model):
    doc = json.loads(path.read_text(encoding="utf-8"))
    where = f"{page['displayName']} / {doc['name']} ({doc['visual']['visualType']})"
    if doc["name"] != path.parent.name:
        errors.append(f"{where}: folder is {path.parent.name}")

    refs = set()
    for role, state in doc["visual"].get("query", {}).get("queryState", {}).items():
        for proj in state["projections"]:
            (_, field), = proj["field"].items()
            expected = f"{field['Expression']['SourceRef']['Entity']}.{field['Property']}"
            refs.add(proj["queryRef"])
            if proj["queryRef"] != expected:
                errors.append(f"{where}: {role} queryRef {proj['queryRef']!r} should be {expected!r}")
    for selector in metadata_selectors(doc["visual"].get("objects", {})):
        if selector not in refs:
            errors.append(f"{where}: formatting targets {selector!r}, which is not in the visual")

    pos = doc["position"]
    if (pos["x"] < 0 or pos["y"] < 0 or pos["width"] <= 0 or pos["height"] <= 0
            or pos["x"] + pos["width"] > page["width"] or pos["y"] + pos["height"] > page["height"]):
        errors.append(f"{where}: outside the page: {pos}")
    return doc, where, check_refs(doc, model, where)


def shown(visual, kind):
    """The title, subTitle or background of a container if it is switched on, else None."""
    entries = visual.get("visualContainerObjects", {}).get(kind, [])
    literal = entries[0]["properties"].get("show", {}).get("expr", {}).get("Literal", {}) if entries else {}
    return entries[0]["properties"] if literal.get("Value") == "true" else None


def check_layers(visuals):
    """visuals: [(document, label)] of one page."""
    for z, n in Counter(d["position"]["z"] for d, _ in visuals).items():
        if n > 1:
            errors.append(f"{visuals[0][1].split(' / ')[0]}: {n} visuals share z {z}")
    order = sorted(visuals, key=lambda v: v[0]["position"]["z"])
    order = [(d, w) for d, w in order if d["visual"]["visualType"] != "shape"
             or shown(d["visual"], "title") or shown(d["visual"], "subTitle") or shown(d["visual"], "background")]
    for i, (low, where_low) in enumerate(order):
        a, va = low["position"], low["visual"]
        panel = va["visualType"] == "shape" and shown(va, "background")
        text = shown(va, "title")
        for high, where_high in order[i + 1:]:
            b, vb = high["position"], high["visual"]
            if (a["x"] >= b["x"] + b["width"] or b["x"] >= a["x"] + a["width"]
                    or a["y"] >= b["y"] + b["height"] or b["y"] >= a["y"] + a["height"]):
                continue
            inside = (a["x"] <= b["x"] and b["x"] + b["width"] <= a["x"] + a["width"]
                      and a["y"] <= b["y"] and b["y"] + b["height"] <= a["y"] + a["height"])
            if panel and not text:  # an empty panel: fine below its content, or below another panel
                if inside or vb["visualType"] == "shape" and shown(vb, "background"):
                    continue
            if panel and text and inside:  # a panel with its own title: content starts below the title
                if b["y"] >= a["y"] + 24:
                    continue
            if va["visualType"] == vb["visualType"] == "scatterChart" and all(a[k] == b[k] for k in ("x", "y", "width", "height")):
                continue
            if (va["visualType"] == "scatterChart" and vb["visualType"] == "shape" and inside
                    and not shown(vb, "background")):
                continue
            errors.append(f"overlap: {where_low} and {where_high}")


def images(node):
    if isinstance(node, dict):
        if "ResourcePackageItem" in node:
            yield node["ResourcePackageItem"]["ItemName"]
        node = list(node.values())
    if isinstance(node, list):
        for value in node:
            yield from images(value)


def main() -> int:
    model, dax, calc, tags = parse_model()
    check_model(model, dax, calc, tags)
    print(f"Model: {len(model)} tables, {sum(len(t['Column']) for t in model.values())} columns, {len(dax)} measures")

    if (REPORT / "report.json").exists():
        errors.append("legacy report.json is still present next to definition/")

    pages_dir = REPORT / "definition" / "pages"
    meta = json.loads((pages_dir / "pages.json").read_text(encoding="utf-8"))
    folders = {p.parent.name for p in pages_dir.glob("*/page.json")}
    if set(meta["pageOrder"]) != folders or len(meta["pageOrder"]) != len(folders):
        errors.append("pages.json pageOrder does not match the page folders")
    if meta["activePageName"] not in folders:
        errors.append("pages.json activePageName is not a page")

    report = json.loads((REPORT / "definition" / "report.json").read_text(encoding="utf-8"))
    registered = {i["name"]: i["path"] for p in report["resourcePackages"]
                  if p["name"] == "RegisteredResources" for i in p["items"]}
    for item in registered.values():
        if not (REPORT / "StaticResources" / "RegisteredResources" / item).exists():
            errors.append(f"report.json registers {item}, which does not exist")

    names, filters, total = [], [], 0
    for name in [n for n in meta["pageOrder"] if n in folders]:
        page = json.loads((pages_dir / name / "page.json").read_text(encoding="utf-8"))
        if page["name"] != name:
            errors.append(f"page folder {name} has name {page['name']}")
        nrefs = check_refs(page, model, f"{page['displayName']} (page)")
        visuals = [check_visual(p, page, model) for p in sorted((pages_dir / name).glob("visuals/*/visual.json"))]
        if not visuals:
            errors.append(f"{page['displayName']}: page has no visuals")
        nrefs += sum(n for _, _, n in visuals)
        check_layers([(v, where) for v, where, _ in visuals])
        for v, where, _ in visuals:
            errors.extend(f"{where}: image {i} is not registered in report.json" for i in images(v) if i not in registered)
        names += [name] + [v["name"] for v, _, _ in visuals]
        for owner in [page] + [v for v, _, _ in visuals]:
            filters += [f["name"] for f in owner.get("filterConfig", {}).get("filters", [])]
        types = Counter(v["visual"]["visualType"] for v, _, _ in visuals)
        print(f"{page['displayName']}: {len(visuals)} visuals, {nrefs} field references")
        print("    " + ", ".join(f"{t} x{n}" for t, n in sorted(types.items())))
        total += nrefs

    errors.extend(f"duplicate name {k}" for k, n in Counter(names + filters).items() if n > 1)
    for err in errors:
        print(f"FAIL  {err}")
    print(f"\n{'FAIL' if errors else 'PASS'}: {total} field references checked, {len(errors)} errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
