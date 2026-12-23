#!/usr/bin/env python3
"""Render 3 publication-grade 1920x1080 Power BI report preview PNGs
from real Gold star-schema CSVs using inline SVG + headless Google Chrome.
"""

import csv
import html
import os
import re
import statistics
import struct
import subprocess
import tempfile
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GOLD_DIR = os.path.join(BASE_DIR, "data", "gold")
OUT_DIR = os.path.join(BASE_DIR, "docs", "images")
os.makedirs(OUT_DIR, exist_ok=True)


def load_csv(name):
    with open(os.path.join(GOLD_DIR, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fnum(val):
    if val is None or val == "":
        return None
    return float(val)


def esc(s):
    return html.escape(str(s), quote=True)


def r_half_up(v, decimals=2):
    """Round half away from zero on the decimal value, like DAX FORMAT and ROUND (8.885 -> 8.89).

    Python's own formatting works on the binary float and gives 8.88.
    """
    size = Decimal(str(round(abs(v), 10))).quantize(Decimal(1).scaleb(-decimals), ROUND_HALF_UP)
    return -size if v < 0 and size else size


def fmt_num(v, signed=False, decimals=2, unit=""):
    if v is None:
        return "—"
    return f"{r_half_up(v, decimals):{'+' if signed else ''}}{unit}"


def fmt_pct(v, signed=False, decimals=2):
    return fmt_num(v, signed, decimals, "%")


def fmt_pp(v, signed=True, decimals=2):
    return fmt_num(v, signed, decimals, " pp")


def margin_wedge(opm, ex_sbc, fcfm):
    return f"{fmt_pct(opm, True)} GAAP OpM vs. {fmt_pct(ex_sbc, True)} Ex-SBC ({fmt_pct(fcfm, True)} FCFM)"


def measure_count():
    path = os.path.join(BASE_DIR, "powerbi", "SaaSBenchmark.SemanticModel", "definition", "tables", "_Measures.tmdl")
    with open(path, encoding="utf-8") as f:
        return len(re.findall(r"^\tmeasure ", f.read(), re.M))


def median_clean(vals):
    clean = [v for v in vals if v is not None]
    return statistics.median(clean) if clean else None


# ---------------------------------------------------------------------------
# Design Tokens (Gustaw Dudek Architectural BI Palette)
# ---------------------------------------------------------------------------
COLORS = {
    "bg": "#F7F8FA",
    "card": "#FFFFFF",
    "border": "#E2E8F0",
    "grid": "#F1F5F9",
    "navy": "#0B192C",
    "blue": "#1D4ED8",
    "blue_soft": "#3B82F6",
    "teal": "#0D9488",
    "coral": "#DC2626",
    "amber": "#D97706",
    "slate": "#64748B",
    "muted": "#94A3B8",
}

TIER_COLORS = {
    "Hyperscale & Platform": "#0B192C",
    "Large-Cap SaaS": "#1D4ED8",
    "Cloud & Security": "#0D9488",
    "DevOps & Data Infra": "#D97706",
    "Vertical & Mid-Cap SaaS": "#64748B",
}

TIER_SHORT = {
    "Hyperscale & Platform": "Hyperscale",
    "Large-Cap SaaS": "Large-Cap SaaS",
    "Cloud & Security": "Cloud & Sec",
    "DevOps & Data Infra": "DevOps & Data",
    "Vertical & Mid-Cap SaaS": "Vertical SaaS",
}

SHARED_CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body {
  width: 1920px;
  height: 1080px;
  overflow: hidden;
  background: #F7F8FA;
  color: #0B192C;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  font-variant-numeric: tabular-nums;
}
.canvas {
  width: 1920px;
  height: 1080px;
  display: flex;
  flex-direction: column;
  padding: 20px 28px 20px 28px;
  gap: 16px;
}
.topbar {
  height: 58px;
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 10px;
  padding: 0 22px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
}
.brand {
  display: flex;
  align-items: center;
  gap: 12px;
}
.brand-mark {
  width: 32px;
  height: 32px;
  border-radius: 7px;
  background: #0B192C;
  color: #FFFFFF;
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 13px;
  letter-spacing: 0.04em;
}
.brand-title {
  font-size: 15px;
  font-weight: 700;
  color: #0B192C;
  letter-spacing: -0.01em;
}
.brand-sub {
  font-size: 11px;
  color: #64748B;
  margin-top: 1px;
}
.nav-tabs {
  display: flex;
  gap: 6px;
  background: #F1F5F9;
  padding: 4px;
  border-radius: 8px;
}
.nav-tab {
  font-size: 12px;
  font-weight: 600;
  color: #475569;
  padding: 6px 14px;
  border-radius: 6px;
  white-space: nowrap;
}
.nav-tab.active {
  background: #0B192C;
  color: #FFFFFF;
}
.ctx-badge {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: #0B192C;
  background: #F8FAFC;
  border: 1px solid #E2E8F0;
  padding: 6px 12px;
  border-radius: 999px;
}
.ctx-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #0D9488;
}
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  height: 112px;
  flex-shrink: 0;
}
.kpi-card {
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 10px;
  padding: 15px 20px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  position: relative;
  overflow: hidden;
}
.kpi-card::before {
  content: '';
  position: absolute;
  top: 0; left: 0; right: 0;
  height: 3px;
  background: var(--accent, #1D4ED8);
}
.kpi-kicker {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: #64748B;
}
.kpi-row {
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.kpi-val {
  font-size: 30px;
  font-weight: 700;
  letter-spacing: -0.025em;
  color: #0B192C;
  line-height: 1.05;
}
.kpi-pill {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}
.pill-teal { background: #CCFBF1; color: #0F766E; }
.pill-coral { background: #FEE2E2; color: #B91C1C; }
.pill-amber { background: #FEF3C7; color: #B45309; }
.pill-blue { background: #DBEAFE; color: #1D4ED8; }
.pill-slate { background: #F1F5F9; color: #475569; }
.kpi-sub {
  font-size: 12px;
  color: #64748B;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.card {
  background: #FFFFFF;
  border: 1px solid #E2E8F0;
  border-radius: 10px;
  padding: 18px 22px;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.card-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
  flex-shrink: 0;
}
.card-kicker {
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: #64748B;
  margin-bottom: 3px;
}
.card-title {
  font-size: 16px;
  font-weight: 700;
  color: #0B192C;
  letter-spacing: -0.01em;
}
.card-sub {
  font-size: 12px;
  color: #64748B;
  margin-top: 2px;
}
.legend-row {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
}
.legend-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  font-weight: 500;
  color: #475569;
  white-space: nowrap;
}
.legend-dot {
  width: 9px;
  height: 9px;
  border-radius: 50%;
  display: inline-block;
}
.legend-line {
  width: 16px;
  height: 3px;
  border-radius: 2px;
  display: inline-block;
}
.tbl {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.2px;
}
.tbl th {
  text-align: left;
  font-size: 10.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: #64748B;
  padding: 7px 8px;
  border-bottom: 1.5px solid #E2E8F0;
  white-space: nowrap;
}
.tbl th.num, .tbl td.num { text-align: right; }
.tbl td {
  padding: 8.5px 8px;
  border-bottom: 1px solid #F1F5F9;
  color: #0B192C;
  vertical-align: middle;
  white-space: nowrap;
}
.tbl tr:last-child td { border-bottom: none; }
.tbl tr.hl-shop { background: #FFFBEB; }
.tbl tr.hl-orcl { background: #FEF2F2; }
.ticker-badge {
  font-weight: 700;
  font-size: 12.5px;
  color: #0B192C;
}
.co-name {
  font-size: 11px;
  color: #64748B;
  display: block;
  max-width: 148px;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tier-tag {
  font-size: 10.5px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 4px;
  background: #F1F5F9;
  color: #475569;
  display: inline-block;
}
.neg { color: #DC2626; font-weight: 600; }
.pos { color: #0F766E; font-weight: 600; }
.r40-bar-wrap {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}
.r40-track {
  width: 58px;
  height: 6px;
  background: #F1F5F9;
  border-radius: 3px;
  overflow: hidden;
}
.r40-fill {
  height: 100%;
  border-radius: 3px;
  background: #0D9488;
}
.footer-note {
  font-size: 11px;
  color: #64748B;
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: 8px;
  border-top: 1px solid #F1F5F9;
  margin-top: auto;
  flex-shrink: 0;
}
"""


def render_topbar(active_idx, badge_text):
    tabs = [
        "01 · Executive Rule of 40",
        "02 · Rate-Regime Macro Shift",
        "03 · SBC & Margin Quality",
    ]
    tab_html = "".join(
        f'<div class="nav-tab{" active" if i == active_idx else ""}">{esc(t)}</div>'
        for i, t in enumerate(tabs)
    )
    return f"""
    <div class="topbar">
      <div class="brand">
        <div class="brand-mark">SB</div>
        <div>
          <div class="brand-title">Public Software &amp; SaaS Efficiency Benchmark</div>
          <div class="brand-sub">SEC EDGAR XBRL · FRED 10Y Treasury · BLS Software Employment · dbt + DuckDB Gold Star Schema</div>
        </div>
      </div>
      <div class="nav-tabs">{tab_html}</div>
      <div class="ctx-badge"><span class="ctx-dot"></span>{esc(badge_text)}</div>
    </div>
    """


def html_page(body):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>{SHARED_CSS}</style>
</head>
<body>
<div class="canvas">
{body}
</div>
</body>
</html>
"""


def capture_png(html_str, out_path):
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        tf.write(html_str)
        tmp_html = tf.name
    try:
        cmd = [
            "/usr/bin/google-chrome",
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            "--window-size=1920,1080",
            f"--screenshot={out_path}",
            f"file://{tmp_html}",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        if os.path.exists(tmp_html):
            os.remove(tmp_html)

    with open(out_path, "rb") as f:
        hdr = f.read(24)
    w, h = struct.unpack(">II", hdr[16:24])
    assert (w, h) == (1920, 1080), f"Expected 1920x1080, got {w}x{h} for {out_path}"
    print(f"Rendered {os.path.basename(out_path)} -> {w}x{h} ({os.path.getsize(out_path):,} bytes)")


# ===========================================================================
# PAGE 1: Executive Rule of 40 Scorecard (2026Q3, 49 Peers)
# ===========================================================================
def build_page1(sc_rows):
    q3 = [r for r in sc_rows if r["calendar_quarter_key"] == "2026Q3"]
    assert len(q3) == 49, f"Expected 49 peers in 2026Q3, got {len(q3)}"

    for r in q3:
        r["_growth"] = fnum(r["revenue_yoy_growth_pct"])
        r["_opm"] = fnum(r["operating_margin_pct"])
        r["_fcfm"] = fnum(r["fcf_margin_pct"])
        r["_r40_op"] = fnum(r["rule_of_40_op_inc"])
        r["_r40_fcf"] = fnum(r["rule_of_40_fcf"])
        r["_sbc"] = fnum(r["sbc_pct_of_rev"])
        r["_rev_m"] = fnum(r["revenue_usd"]) / 1e6

    med_r40_op = median_clean([r["_r40_op"] for r in q3])
    med_r40_fcf = median_clean([r["_r40_fcf"] for r in q3])
    pass_op = sum(1 for r in q3 if r["_r40_op"] is not None and r["_r40_op"] >= 40)
    pass_fcf = sum(1 for r in q3 if r["_r40_fcf"] is not None and r["_r40_fcf"] >= 40)
    q3_sorted = sorted(q3, key=lambda r: r["_r40_op"], reverse=True)
    leader = q3_sorted[0]
    shop = next(r for r in q3 if r["ticker"] == "SHOP")
    shop_rank = next(i + 1 for i, r in enumerate(q3_sorted) if r["ticker"] == "SHOP")
    runner_up = q3_sorted[1]
    orcl = next(r for r in q3 if r["ticker"] == "ORCL")
    med_growth = median_clean([r["_growth"] for r in q3])
    med_opm = median_clean([r["_opm"] for r in q3])

    # Scatter SVG (width=1020, height=690)
    W, H = 1020, 690
    ml, mr, mt, mb = 64, 34, 24, 54
    pw, ph = W - ml - mr, H - mt - mb
    xmin, xmax = -20.0, 86.0
    ymin, ymax = -30.0, 106.0

    def sx(x):
        return ml + (x - xmin) / (xmax - xmin) * pw

    def sy(y):
        return mt + (ymax - y) / (ymax - ymin) * ph

    svg = [f'<svg viewBox="0 0 {W} {H}" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">']

    # Clip path for plot area
    svg.append(f'<defs><clipPath id="p1clip"><rect x="{ml}" y="{mt}" width="{pw}" height="{ph}"/></clipPath></defs>')

    # Shaded >= 40% efficiency region (polygon clipped to plot)
    # Line x + y = 40 -> at x=xmin (-20), y=60; at y=ymin (-30), x=70
    poly_pts = [
        (sx(-20), sy(60)),
        (sx(70), sy(-30)),
        (sx(xmax), sy(-30)),
        (sx(xmax), sy(ymax)),
        (sx(xmin), sy(ymax)),
    ]
    pts_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in poly_pts)
    svg.append(f'<polygon points="{pts_str}" fill="#0D9488" fill-opacity="0.065" clip-path="url(#p1clip)"/>')

    # Gridlines
    for gx in range(-20, 90, 10):
        px = sx(gx)
        stroke = "#CBD5E1" if gx == 0 else "#F1F5F9"
        dash = ' stroke-dasharray="4 4"' if gx == 0 else ""
        svg.append(f'<line x1="{px:.1f}" y1="{mt}" x2="{px:.1f}" y2="{mt+ph}" stroke="{stroke}" stroke-width="{1.3 if gx==0 else 1}"{dash}/>')
        svg.append(f'<text x="{px:.1f}" y="{mt+ph+20}" text-anchor="middle" font-size="11" fill="#64748B">{gx}%</text>')

    for gy in range(-20, 110, 20):
        py = sy(gy)
        stroke = "#CBD5E1" if gy == 0 else "#F1F5F9"
        dash = ' stroke-dasharray="4 4"' if gy == 0 else ""
        svg.append(f'<line x1="{ml}" y1="{py:.1f}" x2="{ml+pw}" y2="{py:.1f}" stroke="{stroke}" stroke-width="{1.3 if gy==0 else 1}"{dash}/>')
        svg.append(f'<text x="{ml-10}" y="{py+4:.1f}" text-anchor="end" font-size="11" fill="#64748B">{gy}%</text>')

    # Rule of 40 diagonal line
    x1, y1 = sx(-20), sy(60)
    x2, y2 = sx(70), sy(-30)
    svg.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#0D9488" stroke-width="2" stroke-dasharray="7 5" clip-path="url(#p1clip)"/>')
    # Diagonal label placed cleanly in lower-right open space along x=52, y=-12
    lx, ly = sx(53.0), sy(-3.5)
    svg.append(f'<text x="{lx:.1f}" y="{ly:.1f}" font-size="11.5" font-weight="700" fill="#0F766E" transform="rotate(35.8 {lx:.1f} {ly:.1f})">Rule of 40 (x + y = 40%)</text>')

    # Zone watermark top-right
    svg.append(f'<text x="{ml+pw-14}" y="{mt+24}" text-anchor="end" font-size="11.5" font-weight="700" fill="#0F766E" letter-spacing="0.04em">RULE OF 40 ZONE (>= 40%) · {pass_op} OF 49 PEERS</text>')

    # Plot points
    callouts = {
        "PLTR": (-16, 18, "end"),
        "APP": (-16, -12, "end"),
        "MSFT": (14, -14, "start"),
        "ORCL": (16, -18, "start"),
        "FTNT": (15, 16, "start"),
        "DOCN": (18, -22, "start"),
        "SHOP": (-18, -14, "end"),
    }

    # Non-callout points first
    for r in q3:
        if r["ticker"] in callouts:
            continue
        cx, cy = sx(r["_opm"]), sy(r["_growth"])
        col = TIER_COLORS[r["peer_tier"]]
        passed = r["_r40_op"] >= 40
        svg.append(
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{5.5 if passed else 4.8}" '
            f'fill="{col}" fill-opacity="{0.82 if passed else 0.45}" '
            f'stroke="#FFFFFF" stroke-width="1.3"/>'
        )

    # Callout points + leader lines + pills
    for tkr, (dx, dy, anchor) in callouts.items():
        r = next(x for x in q3 if x["ticker"] == tkr)
        label = f"{tkr}{f' (#{shop_rank})' if tkr == 'SHOP' else ''} · {fmt_pct(r['_r40_op'], decimals=1)}"
        if r["_fcfm"] < 0:
            label += f" ({fmt_pct(r['_fcfm'], decimals=1)} FCFM)"
        cx, cy = sx(r["_opm"]), sy(r["_growth"])
        col = "#D97706" if tkr == "SHOP" else ("#DC2626" if tkr == "ORCL" else TIER_COLORS[r["peer_tier"]])
        svg.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="8.5" fill="{col}" fill-opacity="0.18"/>')
        svg.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="5.8" fill="{col}" stroke="#FFFFFF" stroke-width="1.8"/>')
        tx, ty = cx + dx, cy + dy
        svg.append(f'<line x1="{cx:.1f}" y1="{cy:.1f}" x2="{tx:.1f}" y2="{ty - 3:.1f}" stroke="{col}" stroke-width="1.2" stroke-opacity="0.7"/>')
        # Pill background for crisp legibility
        tw = len(label) * 6.8 + 14
        rx = tx - tw if anchor == "end" else tx
        svg.append(f'<rect x="{rx:.1f}" y="{ty - 15:.1f}" width="{tw:.1f}" height="20" rx="4" fill="#FFFFFF" fill-opacity="0.94" stroke="{col}" stroke-width="1.1"/>')
        svg.append(f'<text x="{rx + tw/2:.1f}" y="{ty - 1.5:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="{col}">{esc(label)}</text>')

    # Axis titles
    svg.append(f'<text x="{ml + pw/2:.1f}" y="{H - 8}" text-anchor="middle" font-size="12" font-weight="600" fill="#475569">GAAP Operating Margin (%)</text>')
    svg.append(f'<text x="18" y="{mt + ph/2:.1f}" text-anchor="middle" font-size="12" font-weight="600" fill="#475569" transform="rotate(-90 18 {mt + ph/2:.1f})">YoY Revenue Growth (%)</text>')
    svg.append("</svg>")
    scatter_svg = "\n".join(svg)

    # Top-Quartile Table (Top 13 peers from decision.md)
    top13 = q3_sorted[:13]
    rows_html = []
    for idx, r in enumerate(top13, start=1):
        tr_cls = ' class="hl-shop"' if r["ticker"] == "SHOP" else (' class="hl-orcl"' if r["ticker"] == "ORCL" else "")
        bar_w = min(100, max(6, (r["_r40_op"] / 145.0) * 100))
        fcfm_cls = "neg" if r["_fcfm"] < 0 else "pos"
        short_co = (
            r["company_name"]
            .title()
            .replace("Digitalocean", "DigitalOcean")
            .replace("Applovin", "AppLovin")
            .replace("Inc.", "")
            .replace("Corp.", "")
            .replace("Corp", "")
            .replace("Inc", "")
            .strip(" ,.")
        )
        if len(short_co) > 22:
            short_co = short_co[:21] + "…"
        rows_html.append(f"""
        <tr{tr_cls}>
          <td style="font-weight:700;color:#64748B;">{idx}</td>
          <td><span class="ticker-badge">{esc(r['ticker'])}</span><span class="co-name">{esc(short_co)}</span></td>
          <td><span class="tier-tag">{esc(TIER_SHORT[r['peer_tier']])}</span></td>
          <td class="num">{fmt_pct(r['_growth'])}</td>
          <td class="num">{fmt_pct(r['_opm'])}</td>
          <td class="num {fcfm_cls}">{fmt_pct(r['_fcfm'])}</td>
          <td class="num">
            <div class="r40-bar-wrap">
              <div class="r40-track"><div class="r40-fill" style="width:{bar_w:.1f}%;"></div></div>
              <span style="font-weight:700;">{fmt_pct(r['_r40_op'])}</span>
            </div>
          </td>
          <td class="num" style="color:#475569;">{fmt_pct(r['_r40_fcf'])}</td>
        </tr>
        """)

    tier_legend = "".join(
        f'<span class="legend-item"><span class="legend-dot" style="background:{col};"></span>{esc(TIER_SHORT[tier])}</span>'
        for tier, col in TIER_COLORS.items()
    )

    body = f"""
    {render_topbar(0, "2026Q3 Complete · 49 / 49 US-GAAP Peers")}
    <div class="kpi-strip">
      <div class="kpi-card" style="--accent:#1D4ED8;">
        <div class="kpi-kicker">Peer Median Rule of 40 (OpInc)</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pct(med_r40_op)}</div>
          <span class="kpi-pill pill-blue">FCF: {fmt_pct(med_r40_fcf)}</span>
        </div>
        <div class="kpi-sub">{fmt_pp(med_r40_fcf - med_r40_op)} FCF vs. GAAP OpInc spread (SBC &amp; CapEx wedge)</div>
      </div>
      <div class="kpi-card" style="--accent:#0D9488;">
        <div class="kpi-kicker">Rule of 40 Pass Rate (&gt;= 40%)</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pct(pass_op / len(q3) * 100, decimals=1)}</div>
          <span class="kpi-pill pill-teal">{pass_op} / 49 OpInc</span>
        </div>
        <div class="kpi-sub">{pass_fcf} / 49 ({fmt_pct(pass_fcf / len(q3) * 100, decimals=1)}) clear 40% on Free Cash Flow basis</div>
      </div>
      <div class="kpi-card" style="--accent:#0B192C;">
        <div class="kpi-kicker">Top Efficiency Leader (2026Q3)</div>
        <div class="kpi-row">
          <div class="kpi-val">{esc(leader['ticker'])} · {fmt_pct(leader['_r40_op'])}</div>
          <span class="kpi-pill pill-slate">#2 {esc(runner_up['ticker'])} {fmt_pct(runner_up['_r40_op'])}</span>
        </div>
        <div class="kpi-sub">{fmt_pct(leader['_growth'])} YoY growth · {fmt_pct(leader['_opm'])} GAAP OpM · {fmt_pct(leader['_fcfm'])} FCFM</div>
      </div>
      <div class="kpi-card" style="--accent:#D97706;">
        <div class="kpi-kicker">Canadian Large-Cap Benchmark</div>
        <div class="kpi-row">
          <div class="kpi-val">SHOP · {fmt_pct(shop['_r40_op'])}</div>
          <span class="kpi-pill pill-amber">Rank #{shop_rank} / 49</span>
        </div>
        <div class="kpi-sub">{fmt_pct(shop['_growth'])} YoY growth · {fmt_pct(shop['_opm'])} OpM · {fmt_pct(shop['_sbc'])} SBC intensity</div>
      </div>
    </div>

    <div style="display:grid; grid-template-columns: 1.24fr 1fr; gap:16px; flex:1; min-height:0;">
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-kicker">Cross-Sectional Efficiency Map · 2026Q3</div>
            <div class="card-title">YoY Revenue Growth vs. GAAP Operating Margin (49 Peers)</div>
            <div class="card-sub">Peers above the teal diagonal satisfy Rule of 40 (GAAP OpInc basis); ORCL flagged for CapEx-driven FCF divergence</div>
          </div>
          <div class="legend-row">{tier_legend}</div>
        </div>
        <div style="flex:1; min-height:0;">{scatter_svg}</div>
        <div class="footer-note">
          <span>Source: mart_saas_efficiency_scorecard · 2026Q3 complete (49/49 peers; 2026Q4 has early filers like ORCL only)</span>
          <span style="white-space:nowrap;">Med Growth: {fmt_pct(med_growth)} · Med OpM: {fmt_pct(med_opm)}</span>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-kicker">Top-Quartile Efficiency Leaderboard · 2026Q3</div>
            <div class="card-title">Top 13 Rule of 40 Leaders (GAAP Operating Income Basis)</div>
            <div class="card-sub">All 13 leaders maintain SBC &lt; 14% of revenue; SHOP (#11) &amp; ORCL (#4 CapEx FCF divergence) highlighted</div>
          </div>
        </div>
        <div style="flex:1; overflow:hidden;">
          <table class="tbl">
            <thead>
              <tr>
                <th>#</th>
                <th>Peer</th>
                <th>Tier</th>
                <th class="num">YoY Gr.</th>
                <th class="num">OpM</th>
                <th class="num">FCFM</th>
                <th class="num">R40 (OpInc)</th>
                <th class="num">R40 (FCF)</th>
              </tr>
            </thead>
            <tbody>
              {"".join(rows_html)}
            </tbody>
          </table>
        </div>
        <div class="footer-note">
          <span>Amber row = Canadian benchmark (SHOP #{shop_rank}) · Coral row = GAAP vs. FCF divergence (ORCL {fmt_pct(orcl['_fcfm'])} FCFM)</span>
        </div>
      </div>
    </div>
    """
    capture_png(html_page(body), os.path.join(OUT_DIR, "01-executive-rule-of-40.png"))


# ===========================================================================
# PAGE 2: Rate-Regime Efficiency Shift (2019Q1–2026Q3)
# ===========================================================================
def build_page2(sc_rows, macro_rows):
    sub = [
        r for r in sc_rows
        if "2019Q1" <= r["calendar_quarter_key"] <= "2026Q3"
        and fnum(r["revenue_yoy_growth_pct"]) is not None
    ]
    by_q = defaultdict(list)
    for r in sub:
        by_q[r["calendar_quarter_key"]].append(r)

    q_keys = sorted(by_q.keys())
    q_data = []
    for qk in q_keys:
        rows = by_q[qk]
        q_data.append({
            "q": qk,
            "growth": median_clean([fnum(r["revenue_yoy_growth_pct"]) for r in rows]),
            "opm": median_clean([fnum(r["operating_margin_pct"]) for r in rows]),
            "fcfm": median_clean([fnum(r["fcf_margin_pct"]) for r in rows]),
            "dgs10": fnum(rows[0]["dgs10_avg_pct"]),
            "regime": rows[0]["rate_regime"],
            "emp_yoy": fnum(rows[0]["software_emp_yoy_pct"]),
        })

    # Regime aggregates across all scored peer-quarters, as in decision.md. This includes the one
    # 2026Q4 row (ORCL), which the quarterly timeline above leaves out.
    scored_all = [r for r in sc_rows if fnum(r["revenue_yoy_growth_pct"]) is not None]
    by_reg = defaultdict(list)
    for r in scored_all:
        by_reg[r["rate_regime"]].append(r)

    reg_order = [
        ("ZIRP (<2.0%)", "ZIRP (<2.0%)", "#1D4ED8"),
        ("Hiking / Transition (2.0%-3.5%)", "Transition (2.0–3.5%)", "#D97706"),
        ("Higher-for-Longer (>=3.5%)", "Higher-for-Longer (>=3.5%)", "#0B192C"),
    ]
    reg_stats = {}
    for key, label, col in reg_order:
        rows = by_reg[key]
        reg_stats[key] = {
            "label": label,
            "color": col,
            "n": len(rows),
            "growth": median_clean([fnum(r["revenue_yoy_growth_pct"]) for r in rows]),
            "opm": median_clean([fnum(r["operating_margin_pct"]) for r in rows]),
            "fcfm": median_clean([fnum(r["fcf_margin_pct"]) for r in rows]),
            "r40_op": median_clean([fnum(r["rule_of_40_op_inc"]) for r in rows]),
            "emp_yoy": median_clean([fnum(r["software_emp_yoy_pct"]) for r in rows]),
            "dgs10": median_clean([fnum(r["dgs10_avg_pct"]) for r in rows]),
        }

    zirp = reg_stats["ZIRP (<2.0%)"]
    hfl = reg_stats["Higher-for-Longer (>=3.5%)"]
    hiking = reg_stats["Hiking / Transition (2.0%-3.5%)"]
    # Differences of medians rounded to 0.01%, like the Rate-Regime Delta measures
    d_growth, d_opm, d_fcfm = (r_half_up(hfl[k]) - r_half_up(zirp[k]) for k in ("growth", "opm", "fcfm"))

    # --- Top Timeline SVG (W=1820, H=355) ---
    W, H = 1820, 355
    ml, mr, mt, mb = 60, 152, 30, 36
    pw, ph = W - ml - mr, H - mt - mb
    n_q = len(q_data)

    def tx(i):
        return ml + (i / (n_q - 1)) * pw

    ymin_l, ymax_l = -10.0, 42.0
    ymin_r, ymax_r = 0.0, 6.0

    def syl(v):
        return mt + (ymax_l - v) / (ymax_l - ymin_l) * ph

    def syr(v):
        return mt + (ymax_r - v) / (ymax_r - ymin_r) * ph

    svg1 = [f'<svg viewBox="0 0 {W} {H}" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">']

    # Regime vertical bands
    band_colors = {
        "ZIRP (<2.0%)": "#DBEAFE",
        "Hiking / Transition (2.0%-3.5%)": "#FEF3C7",
        "Higher-for-Longer (>=3.5%)": "#F1F5F9",
    }
    # Group contiguous spans
    spans = []
    start = 0
    for i in range(1, n_q + 1):
        if i == n_q or q_data[i]["regime"] != q_data[start]["regime"]:
            spans.append((start, i - 1, q_data[start]["regime"]))
            start = i

    step_x = pw / (n_q - 1)
    for s_i, e_i, reg in spans:
        x_left = max(ml, tx(s_i) - step_x * 0.5)
        x_right = min(ml + pw, tx(e_i) + step_x * 0.5)
        svg1.append(f'<rect x="{x_left:.1f}" y="{mt}" width="{x_right - x_left:.1f}" height="{ph}" fill="{band_colors[reg]}" fill-opacity="0.55"/>')
        if (e_i - s_i) >= 1:
            short_lbl = "ZIRP (<2.0%)" if "ZIRP" in reg else ("Hiking" if "Hiking" in reg else "Higher-for-Longer (>=3.5%)")
            lbl_col = "#1D4ED8" if "ZIRP" in reg else ("#B45309" if "Hiking" in reg else "#475569")
            svg1.append(f'<text x="{(x_left + x_right)/2:.1f}" y="{mt - 10}" text-anchor="middle" font-size="11" font-weight="700" fill="{lbl_col}" letter-spacing="0.03em">{esc(short_lbl)}</text>')

    # Horizontal gridlines (left axis)
    for gy in [-10, 0, 10, 20, 30, 40]:
        py = syl(gy)
        stroke = "#94A3B8" if gy == 0 else "#E2E8F0"
        svg1.append(f'<line x1="{ml}" y1="{py:.1f}" x2="{ml+pw}" y2="{py:.1f}" stroke="{stroke}" stroke-width="{1.2 if gy==0 else 0.9}" stroke-dasharray="{"" if gy==0 else "3 3"}"/>')
        svg1.append(f'<text x="{ml-10}" y="{py+4:.1f}" text-anchor="end" font-size="11" fill="#64748B">{gy}%</text>')

    # Right axis ticks (10Y Treasury)
    for ry in [0, 1.5, 3.0, 4.5, 6.0]:
        py = syr(ry)
        svg1.append(f'<text x="{ml+pw+10}" y="{py+4:.1f}" text-anchor="start" font-size="11" fill="#B45309">{ry:.1f}%</text>')

    # X axis labels (every 2nd quarter + last)
    for i, d in enumerate(q_data):
        if i % 2 == 0 or i == n_q - 1:
            svg1.append(f'<text x="{tx(i):.1f}" y="{mt+ph+20}" text-anchor="middle" font-size="10.5" fill="#64748B">{esc(d["q"])}</text>')

    def poly_path(vals, yfn):
        return " ".join(f"{'M' if i==0 else 'L'}{tx(i):.1f},{yfn(v):.1f}" for i, v in enumerate(vals))

    # Draw series
    svg1.append(f'<path d="{poly_path([d["dgs10"] for d in q_data], syr)}" fill="none" stroke="#D97706" stroke-width="2.2" stroke-dasharray="6 4"/>')
    svg1.append(f'<path d="{poly_path([d["fcfm"] for d in q_data], syl)}" fill="none" stroke="#0D9488" stroke-width="2.4"/>')
    svg1.append(f'<path d="{poly_path([d["growth"] for d in q_data], syl)}" fill="none" stroke="#1D4ED8" stroke-width="2.8"/>')
    svg1.append(f'<path d="{poly_path([d["opm"] for d in q_data], syl)}" fill="none" stroke="#0B192C" stroke-width="2.8"/>')

    # Terminal markers + direct right-side badges (spaced cleanly)
    last = q_data[-1]
    ex = tx(n_q - 1)
    end_labels = [
        (syr(last["dgs10"]), "#D97706", f"10Y {fmt_pct(last['dgs10'])}"),
        (syl(last["fcfm"]), "#0D9488", f"FCFM {fmt_pct(last['fcfm'], decimals=1)}"),
        (syl(last["growth"]), "#1D4ED8", f"Growth {fmt_pct(last['growth'], decimals=1)}"),
        (syl(last["opm"]), "#0B192C", f"OpM {fmt_pct(last['opm'], decimals=1)}"),
    ]
    # Sort by y and enforce minimum 21px vertical spacing
    end_labels.sort(key=lambda t: t[0])
    adj_y = []
    for raw_y, col, lbl in end_labels:
        y_pos = raw_y
        if adj_y and y_pos - adj_y[-1][0] < 21:
            y_pos = adj_y[-1][0] + 21
        adj_y.append((y_pos, raw_y, col, lbl))

    for y_pos, raw_y, col, lbl in adj_y:
        svg1.append(f'<circle cx="{ex:.1f}" cy="{raw_y:.1f}" r="4.2" fill="{col}" stroke="#FFFFFF" stroke-width="1.5"/>')
        svg1.append(f'<text x="{ml+pw+46}" y="{y_pos+4:.1f}" font-size="11" font-weight="700" fill="{col}">{esc(lbl)}</text>')

    svg1.append("</svg>")
    timeline_svg = "\n".join(svg1)

    # --- Bottom-Left: Regime Comparison Grouped Bars (W=860, H=245) ---
    BW, BH = 860, 245
    bml, bmr, bmt, bmb = 48, 20, 26, 40
    bpw, bph = BW - bml - bmr, BH - bmt - bmb
    metrics = [
        ("YoY Growth", "growth"),
        ("GAAP OpM", "opm"),
        ("FCF Margin", "fcfm"),
        ("Rule of 40 (OpInc)", "r40_op"),
    ]
    bymin, bymax = -6.0, 36.0

    def bsy(v):
        return bmt + (bymax - v) / (bymax - bymin) * bph

    svg2 = [f'<svg viewBox="0 0 {BW} {BH}" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">']
    for gy in [0, 10, 20, 30]:
        py = bsy(gy)
        svg2.append(f'<line x1="{bml}" y1="{py:.1f}" x2="{bml+bpw}" y2="{py:.1f}" stroke="{"#94A3B8" if gy==0 else "#F1F5F9"}" stroke-width="{1.2 if gy==0 else 1}"/>')
        svg2.append(f'<text x="{bml-8}" y="{py+4:.1f}" text-anchor="end" font-size="10.5" fill="#64748B">{gy}%</text>')

    grp_w = bpw / len(metrics)
    bar_w = 40
    gap = 8
    y0 = bsy(0)

    for gi, (mlbl, mkey) in enumerate(metrics):
        cx = bml + grp_w * (gi + 0.5)
        start_x = cx - (3 * bar_w + 2 * gap) / 2
        for ri, (rkey, _, rcol) in enumerate(reg_order):
            val = reg_stats[rkey][mkey]
            bx = start_x + ri * (bar_w + gap)
            vy = bsy(val)
            top = min(vy, y0)
            bh = max(2, abs(y0 - vy))
            svg2.append(f'<rect x="{bx:.1f}" y="{top:.1f}" width="{bar_w}" height="{bh:.1f}" rx="4" fill="{rcol}" fill-opacity="0.9"/>')
            lbl_y = top - 6 if val >= 0 else top + bh + 13
            svg2.append(f'<text x="{bx + bar_w/2:.1f}" y="{lbl_y:.1f}" text-anchor="middle" font-size="10.5" font-weight="700" fill="{rcol}">{fmt_pct(val, decimals=1)}</text>')
        svg2.append(f'<text x="{cx:.1f}" y="{BH - 10}" text-anchor="middle" font-size="12" font-weight="600" fill="#0B192C">{esc(mlbl)}</text>')

    svg2.append("</svg>")
    regime_bar_svg = "\n".join(svg2)

    # --- Bottom-Right: BLS Software Publishers Employment YoY (2019–2026) ---
    m_sub = [
        r for r in macro_rows
        if r["month_key"] >= "2019-01" and fnum(r["software_emp_yoy_pct"]) is not None
    ]
    EW, EH = 860, 245
    eml, emr, emt, emb = 48, 28, 24, 38
    epw, eph = EW - eml - emr, EH - emt - emb
    eymin, eymax = -5.0, 18.0

    def esx(i):
        return eml + (i / (len(m_sub) - 1)) * epw

    def esy(v):
        return emt + (eymax - v) / (eymax - eymin) * eph

    svg3 = [f'<svg viewBox="0 0 {EW} {EH}" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">']
    for gy in [-5, 0, 5, 10, 15]:
        py = esy(gy)
        svg3.append(f'<line x1="{eml}" y1="{py:.1f}" x2="{eml+epw}" y2="{py:.1f}" stroke="{"#94A3B8" if gy==0 else "#F1F5F9"}" stroke-width="{1.2 if gy==0 else 1}"/>')
        svg3.append(f'<text x="{eml-8}" y="{py+4:.1f}" text-anchor="end" font-size="10.5" fill="#64748B">{gy:+}%</text>')

    # Year ticks
    seen_y = set()
    for i, r in enumerate(m_sub):
        yr = r["month_key"][:4]
        if yr not in seen_y and r["month_key"].endswith("-01"):
            seen_y.add(yr)
            svg3.append(f'<text x="{esx(i):.1f}" y="{EH - 10}" text-anchor="middle" font-size="11" fill="#64748B">{yr}</text>')

    vals = [fnum(r["software_emp_yoy_pct"]) for r in m_sub]
    line_d = " ".join(f"{'M' if i==0 else 'L'}{esx(i):.1f},{esy(v):.1f}" for i, v in enumerate(vals))
    area_d = f"{line_d} L{esx(len(vals)-1):.1f},{esy(0):.1f} L{esx(0):.1f},{esy(0):.1f} Z"
    svg3.append(f'<path d="{area_d}" fill="#1D4ED8" fill-opacity="0.10"/>')
    svg3.append(f'<path d="{line_d}" fill="none" stroke="#1D4ED8" stroke-width="2.4"/>')

    # Peak & trough callouts
    peak_i = max(range(len(vals)), key=lambda i: vals[i])
    trough_i = min(range(len(vals)), key=lambda i: vals[i])
    px, py = esx(peak_i), esy(vals[peak_i])
    tx_, ty_ = esx(trough_i), esy(vals[trough_i])
    svg3.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="#D97706" stroke="#FFFFFF" stroke-width="1.5"/>')
    svg3.append(f'<text x="{px + 10:.1f}" y="{py + 4:.1f}" font-size="11" font-weight="700" fill="#B45309">Peak {fmt_pct(vals[peak_i], True, 1)} ({m_sub[peak_i]["month_key"]})</text>')
    svg3.append(f'<circle cx="{tx_:.1f}" cy="{ty_:.1f}" r="4.5" fill="#DC2626" stroke="#FFFFFF" stroke-width="1.5"/>')
    svg3.append(f'<text x="{tx_ + 10:.1f}" y="{ty_ + 4:.1f}" font-size="11" font-weight="700" fill="#DC2626">Trough {fmt_pct(vals[trough_i], True, 1)} ({m_sub[trough_i]["month_key"]})</text>')
    # Latest point
    lx, ly = esx(len(vals)-1), esy(vals[-1])
    svg3.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.5" fill="#0B192C" stroke="#FFFFFF" stroke-width="1.5"/>')
    svg3.append(f'<rect x="{lx - 118:.1f}" y="{ly - 48:.1f}" width="114" height="20" rx="4" fill="#FFFFFF" fill-opacity="0.95" stroke="#0B192C" stroke-width="1"/>')
    svg3.append(f'<text x="{lx - 61:.1f}" y="{ly - 34.5:.1f}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#0B192C">H4L Med {fmt_pct(hfl['emp_yoy'], True)}</text>')
    svg3.append(f'<line x1="{lx:.1f}" y1="{ly:.1f}" x2="{lx - 18:.1f}" y2="{ly - 28:.1f}" stroke="#0B192C" stroke-width="1" stroke-dasharray="2 2"/>')
    svg3.append("</svg>")
    emp_svg = "\n".join(svg3)

    body = f"""
    {render_topbar(1, f"Macro Cycle · {len(scored_all):,} Scored Peer-Quarters since 2019Q1")}
    <div class="kpi-strip">
      <div class="kpi-card" style="--accent:#DC2626;">
        <div class="kpi-kicker">Median YoY Growth Shift</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pp(d_growth)}</div>
          <span class="kpi-pill pill-coral">Compression</span>
        </div>
        <div class="kpi-sub">ZIRP {fmt_pct(zirp['growth'])} → Higher-for-Longer {fmt_pct(hfl['growth'])}</div>
      </div>
      <div class="kpi-card" style="--accent:#0D9488;">
        <div class="kpi-kicker">Median GAAP Op Margin Shift</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pp(d_opm)}</div>
          <span class="kpi-pill pill-teal">Expansion</span>
        </div>
        <div class="kpi-sub">ZIRP {fmt_pct(zirp['opm'], True)} → Higher-for-Longer {fmt_pct(hfl['opm'], True)}</div>
      </div>
      <div class="kpi-card" style="--accent:#1D4ED8;">
        <div class="kpi-kicker">Median FCF Margin Shift</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pp(d_fcfm)}</div>
          <span class="kpi-pill pill-blue">Cash Discipline</span>
        </div>
        <div class="kpi-sub">ZIRP {fmt_pct(zirp['fcfm'])} → Higher-for-Longer {fmt_pct(hfl['fcfm'])}</div>
      </div>
      <div class="kpi-card" style="--accent:#0B192C;">
        <div class="kpi-kicker">BLS Software Employment YoY · Higher-for-Longer Median</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pct(hfl['emp_yoy'], True)}</div>
          <span class="kpi-pill pill-slate">Down from {fmt_pct(zirp['emp_yoy'], True)}</span>
        </div>
        <div class="kpi-sub">Transition-regime median was {fmt_pct(hiking['emp_yoy'], True)}, before the hiring reset</div>
      </div>
    </div>

    <div class="card" style="height:452px; flex-shrink:0;">
      <div class="card-head">
        <div>
          <div class="card-kicker">Structural Rotation · Growth-at-All-Costs to Operating Discipline</div>
          <div class="card-title">Quarterly Peer Median Growth, GAAP OpM &amp; FCFM Overlaid with FRED 10Y Treasury Yield (2019Q1–2026Q3)</div>
        </div>
        <div class="legend-row">
          <span class="legend-item"><span class="legend-line" style="background:#1D4ED8;"></span>Median YoY Growth (L)</span>
          <span class="legend-item"><span class="legend-line" style="background:#0D9488;"></span>Median FCF Margin (L)</span>
          <span class="legend-item"><span class="legend-line" style="background:#0B192C;"></span>Median GAAP OpM (L)</span>
          <span class="legend-item"><span class="legend-line" style="background:#D97706;"></span>FRED 10Y DGS10 (R, dashed)</span>
        </div>
      </div>
      <div style="flex:1; min-height:0;">{timeline_svg}</div>
    </div>

    <div style="display:grid; grid-template-columns: 1fr 1fr; gap:16px; flex:1; min-height:0;">
      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-kicker">Regime Medians · {len(scored_all):,} Scored Peer-Quarters</div>
            <div class="card-title">SaaS Efficiency Metrics Across Treasury Yield Regimes</div>
          </div>
          <div class="legend-row">
            <span class="legend-item"><span class="legend-dot" style="background:#1D4ED8;"></span>ZIRP (&lt;2.0%)</span>
            <span class="legend-item"><span class="legend-dot" style="background:#D97706;"></span>Transition (2–3.5%)</span>
            <span class="legend-item"><span class="legend-dot" style="background:#0B192C;"></span>Higher-for-Longer (&gt;=3.5%)</span>
          </div>
        </div>
        <div style="flex:1; min-height:0;">{regime_bar_svg}</div>
      </div>

      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-kicker">Labor Market Synchronization · BLS CES5051320001</div>
            <div class="card-title">US Software Publishers Employment YoY % (2019–2026)</div>
          </div>
          <span class="kpi-pill pill-slate">Monthly Series · BLS</span>
        </div>
        <div style="flex:1; min-height:0;">{emp_svg}</div>
      </div>
    </div>
    """
    capture_png(html_page(body), os.path.join(OUT_DIR, "02-rate-regime-macro-shift.png"))


# ===========================================================================
# PAGE 3: SBC Drag & Margin Quality Audit (TTM 2025Q4–2026Q3)
# ===========================================================================
def build_page3(sc_rows, fact_rows):
    ttm_qs = {"2025Q4", "2026Q1", "2026Q2", "2026Q3"}
    ttm = [r for r in sc_rows if r["calendar_quarter_key"] in ttm_qs]
    by_tier = defaultdict(list)
    for r in ttm:
        by_tier[r["peer_tier"]].append(r)

    tier_rows = []
    for tier, rows in by_tier.items():
        opms = [fnum(r["operating_margin_pct"]) for r in rows]
        sbcs = [fnum(r["sbc_pct_of_rev"]) for r in rows]
        ex_sbcs = [
            fnum(r["operating_margin_pct"]) + fnum(r["sbc_pct_of_rev"])
            for r in rows
            if fnum(r["operating_margin_pct"]) is not None and fnum(r["sbc_pct_of_rev"]) is not None
        ]
        fcfms = [fnum(r["fcf_margin_pct"]) for r in rows]
        tier_rows.append({
            "tier": tier,
            "n": len(rows),
            "opm": median_clean(opms),
            "sbc": median_clean(sbcs),
            "ex_sbc": median_clean(ex_sbcs),
            "fcfm": median_clean(fcfms),
        })
    tier_rows.sort(key=lambda x: x["sbc"], reverse=True)

    # Top 10 Highest SBC peers in 2026Q3 (matches decision.md: GTLB, SNOW, ZS, FROG, S, ...)
    q3 = [r for r in sc_rows if r["calendar_quarter_key"] == "2026Q3" and fnum(r["sbc_pct_of_rev"]) is not None]
    facts = {r["financial_quarter_sk"]: r for r in fact_rows}
    for r in q3:
        r["_opm"] = fnum(r["operating_margin_pct"])
        r["_sbc"] = fnum(r["sbc_pct_of_rev"])
        # From USD facts like the DAX measure: adding the two rounded mart columns is 0.01 pp off for some peers
        fact = facts[r["financial_quarter_sk"]]
        r["_ex_sbc"] = (fnum(fact["operating_income_usd"]) + fnum(fact["sbc_expense_usd"])) / fnum(fact["revenue_usd"]) * 100
        r["_fcfm"] = fnum(r["fcf_margin_pct"])
        r["_r40_op"] = fnum(r["rule_of_40_op_inc"])
    top10_sbc = sorted(q3, key=lambda r: r["_sbc"], reverse=True)[:10]
    peak, second = top10_sbc[:2]
    zs, frog = (next(r for r in q3 if r["ticker"] == t) for t in ("ZS", "FROG"))
    tiers = {t["tier"]: t for t in tier_rows}
    cloud, hyper, devops = (tiers[t] for t in ("Cloud & Security", "Hyperscale & Platform", "DevOps & Data Infra"))
    assert cloud is tier_rows[0] and hyper is tier_rows[-1], "Highest Tier / Lowest Dilution pills no longer hold"

    # --- Tier Dilution Bridge SVG (W=960, H=400) ---
    W, H = 960, 400
    ml, mr, mt, mb = 188, 250, 26, 36
    pw, ph = W - ml - mr, H - mt - mb
    xmin, xmax = -10.0, 45.0

    def sx(v):
        return ml + (v - xmin) / (xmax - xmin) * pw

    svg = [f'<svg viewBox="0 0 {W} {H}" width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">']
    for gx in [-10, 0, 10, 20, 30, 40]:
        px = sx(gx)
        svg.append(f'<line x1="{px:.1f}" y1="{mt}" x2="{px:.1f}" y2="{mt+ph}" stroke="{"#94A3B8" if gx==0 else "#F1F5F9"}" stroke-width="{1.3 if gx==0 else 1}"/>')
        svg.append(f'<text x="{px:.1f}" y="{mt+ph+20}" text-anchor="middle" font-size="11" fill="#64748B">{gx:+}%</text>')

    # Column headers on right readout
    rx_cols = [ml + pw + 34, ml + pw + 94, ml + pw + 156, ml + pw + 216]
    for cx_, hdr in zip(rx_cols, ["GAAP OpM", "SBC %", "Ex-SBC", "FCFM"]):
        svg.append(f'<text x="{cx_}" y="{mt - 8}" text-anchor="end" font-size="10.5" font-weight="700" fill="#64748B">{hdr}</text>')

    row_h = ph / len(tier_rows)
    for i, tr in enumerate(tier_rows):
        cy = mt + row_h * (i + 0.5)
        if i % 2 == 1:
            svg.append(f'<rect x="0" y="{mt + i*row_h:.1f}" width="{W}" height="{row_h:.1f}" fill="#F8FAFC"/>')

        # Tier label left
        svg.append(f'<text x="8" y="{cy - 4:.1f}" font-size="13" font-weight="700" fill="#0B192C">{esc(tr["tier"])}</text>')
        svg.append(f'<text x="8" y="{cy + 13:.1f}" font-size="11" fill="#64748B">{tr["n"]} TTM company-quarters</text>')

        x_opm = sx(tr["opm"])
        x_ex = sx(tr["ex_sbc"])
        x_fcf = sx(tr["fcfm"])

        # Coral bridge bar from GAAP OpM to Ex-SBC OpM (visualizes the SBC wedge)
        svg.append(f'<rect x="{min(x_opm, x_ex):.1f}" y="{cy - 6:.1f}" width="{abs(x_ex - x_opm):.1f}" height="12" rx="6" fill="#DC2626" fill-opacity="0.22"/>')
        svg.append(f'<line x1="{x_opm:.1f}" y1="{cy:.1f}" x2="{x_ex:.1f}" y2="{cy:.1f}" stroke="#DC2626" stroke-width="2.5"/>')

        # Midpoint SBC wedge label
        mid_x = (x_opm + x_ex) / 2
        svg.append(f'<text x="{mid_x:.1f}" y="{cy - 11:.1f}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#B91C1C">{fmt_pct(tr["sbc"], True, 1)} SBC</text>')

        # Dots: Navy = GAAP OpM, Blue = Ex-SBC OpM, Teal diamond = FCFM
        svg.append(f'<circle cx="{x_opm:.1f}" cy="{cy:.1f}" r="6.5" fill="#0B192C" stroke="#FFFFFF" stroke-width="1.8"/>')
        svg.append(f'<circle cx="{x_ex:.1f}" cy="{cy:.1f}" r="6.5" fill="#1D4ED8" stroke="#FFFFFF" stroke-width="1.8"/>')
        d = 6.2
        svg.append(f'<polygon points="{x_fcf:.1f},{cy-d:.1f} {x_fcf+d:.1f},{cy:.1f} {x_fcf:.1f},{cy+d:.1f} {x_fcf-d:.1f},{cy:.1f}" fill="#0D9488" stroke="#FFFFFF" stroke-width="1.5"/>')

        # Right tabular readout
        opm_col = "#DC2626" if tr["opm"] < 0 else "#0B192C"
        svg.append(f'<text x="{rx_cols[0]}" y="{cy+4:.1f}" text-anchor="end" font-size="12" font-weight="700" fill="{opm_col}">{fmt_pct(tr["opm"], True)}</text>')
        svg.append(f'<text x="{rx_cols[1]}" y="{cy+4:.1f}" text-anchor="end" font-size="12" font-weight="700" fill="#B91C1C">{fmt_pct(tr["sbc"])}</text>')
        svg.append(f'<text x="{rx_cols[2]}" y="{cy+4:.1f}" text-anchor="end" font-size="12" font-weight="700" fill="#1D4ED8">{fmt_pct(tr["ex_sbc"], True)}</text>')
        svg.append(f'<text x="{rx_cols[3]}" y="{cy+4:.1f}" text-anchor="end" font-size="12" font-weight="700" fill="#0F766E">{fmt_pct(tr["fcfm"])}</text>')

    svg.append("</svg>")
    bridge_svg = "\n".join(svg)

    # Top 10 SBC Outliers Table
    sbc_rows_html = []
    for idx, r in enumerate(top10_sbc, start=1):
        bar_w = (r["_sbc"] / 28.0) * 100
        hl = ' style="background:#FEF2F2;"' if idx <= 5 else ""
        opm_cls = "neg" if r["_opm"] < 0 else "pos"
        sbc_rows_html.append(f"""
        <tr{hl}>
          <td style="font-weight:700;color:#64748B;padding:15px 8px;">{idx}</td>
          <td><span class="ticker-badge">{esc(r['ticker'])}</span></td>
          <td><span class="tier-tag">{esc(TIER_SHORT[r['peer_tier']])}</span></td>
          <td class="num">
            <div class="r40-bar-wrap">
              <div class="r40-track" style="width:74px;"><div class="r40-fill" style="width:{bar_w:.1f}%;background:#DC2626;"></div></div>
              <span style="font-weight:700;color:#B91C1C;">{fmt_pct(r['_sbc'])}</span>
            </div>
          </td>
          <td class="num {opm_cls}">{fmt_pct(r['_opm'], signed=True)}</td>
          <td class="num" style="color:#1D4ED8;font-weight:600;">{fmt_pct(r['_ex_sbc'], signed=True)}</td>
          <td class="num pos">{fmt_pct(r['_fcfm'])}</td>
          <td class="num" style="color:#475569;">{fmt_pct(r['_r40_op'])}</td>
        </tr>
        """)

    body = f"""
    {render_topbar(2, "TTM 2025Q4–2026Q3 · Margin Quality & Governance Audit")}
    <div class="kpi-strip">
      <div class="kpi-card" style="--accent:#DC2626;">
        <div class="kpi-kicker">Cloud &amp; Security SBC Drag (TTM)</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pct(cloud['sbc'])}</div>
          <span class="kpi-pill pill-coral">Highest Tier</span>
        </div>
        <div class="kpi-sub">{margin_wedge(cloud['opm'], cloud['ex_sbc'], cloud['fcfm'])}</div>
      </div>
      <div class="kpi-card" style="--accent:#0D9488;">
        <div class="kpi-kicker">Hyperscale &amp; Platform SBC (TTM)</div>
        <div class="kpi-row">
          <div class="kpi-val">{fmt_pct(hyper['sbc'])}</div>
          <span class="kpi-pill pill-teal">Lowest Dilution</span>
        </div>
        <div class="kpi-sub">{margin_wedge(hyper['opm'], hyper['ex_sbc'], hyper['fcfm'])}</div>
      </div>
      <div class="kpi-card" style="--accent:#D97706;">
        <div class="kpi-kicker">Peak SBC Outlier (2026Q3)</div>
        <div class="kpi-row">
          <div class="kpi-val">{esc(peak['ticker'])} · {fmt_pct(peak['_sbc'])}</div>
          <span class="kpi-pill pill-amber">#2 {esc(second['ticker'])} {fmt_pct(second['_sbc'])}</span>
        </div>
        <div class="kpi-sub">{margin_wedge(peak['_opm'], peak['_ex_sbc'], peak['_fcfm'])}</div>
      </div>
      <div class="kpi-card" style="--accent:#0B192C;">
        <div class="kpi-kicker">dbt &amp; Warehouse Quality Gate</div>
        <div class="kpi-row">
          <div class="kpi-val">58 / 58 PASS</div>
          <span class="kpi-pill pill-teal">21/21 pytest</span>
        </div>
        <div class="kpi-sub">14 models · 2 SCD2 snapshots · 42 dbt tests · 5/5 freshness</div>
      </div>
    </div>

    <div style="display:grid; grid-template-columns: 1.15fr 1fr; gap:16px; flex:1; min-height:0;">
      <div style="display:flex; flex-direction:column; gap:16px; min-height:0;">
        <div class="card" style="flex:1.45; min-height:0;">
          <div class="card-head">
            <div>
              <div class="card-kicker">Peer-Tier Equity Dilution Wedge · TTM 2025Q4–2026Q3</div>
              <div class="card-title">GAAP Operating Margin vs. SBC % Drag, Ex-SBC OpM &amp; FCF Margin</div>
            </div>
            <div class="legend-row">
              <span class="legend-item"><span class="legend-dot" style="background:#0B192C;"></span>GAAP OpM</span>
              <span class="legend-item"><span class="legend-line" style="background:#DC2626;"></span>SBC Wedge</span>
              <span class="legend-item"><span class="legend-dot" style="background:#1D4ED8;"></span>Ex-SBC OpM</span>
              <span class="legend-item"><span class="legend-dot" style="background:#0D9488;border-radius:1px;transform:rotate(45deg);"></span>FCF Margin</span>
            </div>
          </div>
          <div style="flex:1; min-height:0;">{bridge_svg}</div>
        </div>

        <div class="card" style="flex:0.95; min-height:0;">
          <div class="card-head" style="margin-bottom:10px;">
            <div>
              <div class="card-kicker">Warehouse Lineage &amp; Analytical Governance</div>
              <div class="card-title">Verified Data Contract &amp; FP&amp;A Benchmarking Recommendation</div>
            </div>
            <span class="kpi-pill pill-teal">58/58 dbt build · 5/5 freshness · 21/21 pytest</span>
          </div>
          <div style="display:grid; grid-template-columns: repeat(3, 1fr); gap:12px; margin-bottom:12px;">
            <div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:11px 14px;">
              <div style="font-size:10.5px;font-weight:700;color:#64748B;text-transform:uppercase;letter-spacing:0.05em;">Bronze · Raw Sources</div>
              <div style="font-size:14px;font-weight:700;color:#0B192C;margin-top:3px;">SEC XBRL · FRED · BLS</div>
              <div style="font-size:11.5px;color:#475569;margin-top:2px;">49 US-GAAP peers · SHA-256 manifest · rate-limited ingest</div>
            </div>
            <div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:11px 14px;">
              <div style="font-size:10.5px;font-weight:700;color:#64748B;text-transform:uppercase;letter-spacing:0.05em;">Silver · dbt Core + DuckDB</div>
              <div style="font-size:14px;font-weight:700;color:#0B192C;margin-top:3px;">14 Models · 42 Tests</div>
              <div style="font-size:11.5px;color:#475569;margin-top:2px;">SCD2 dim_company · 3M standalone derivation · fiscal alignment</div>
            </div>
            <div style="background:#F8FAFC; border:1px solid #E2E8F0; border-radius:8px; padding:11px 14px;">
              <div style="font-size:10.5px;font-weight:700;color:#64748B;text-transform:uppercase;letter-spacing:0.05em;">Gold · PBIP Star Schema</div>
              <div style="font-size:14px;font-weight:700;color:#0B192C;margin-top:3px;">6 Tables · {measure_count()} DAX Measures</div>
              <div style="font-size:11.5px;color:#475569;margin-top:2px;">1:1 CSV/Parquet parity · zero implicit measures · {len(sc_rows):,} co-qtrs</div>
            </div>
          </div>
          <div style="font-size:12px; color:#334155; line-height:1.45; background:#FFFBEB; border-left:3px solid #D97706; padding:9px 12px; border-radius:0 6px 6px 0;">
            <strong style="color:#0B192C;">Operational Takeaway:</strong> Benchmark Cloud &amp; Security ({fmt_pct(cloud['sbc'])} SBC) and DevOps &amp; Data Infra ({fmt_pct(devops['sbc'])} SBC) using <strong>both</strong> Rule of 40 (GAAP OpInc) and Rule of 40 (FCF) side-by-side — FCF margin alone masks a ~20% revenue equity-dilution transfer in those two tiers.
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div>
            <div class="card-kicker">Highest Equity-Dilution Outliers · 2026Q3</div>
            <div class="card-title">Top 10 Highest SBC % of Revenue Peers</div>
            <div class="card-sub">Top 5 flagged in coral ({', '.join(r['ticker'] for r in top10_sbc[:5])}); note ZS ({fmt_pct(zs['_opm'], True)} OpM vs. {fmt_pct(zs['_fcfm'], True)} FCFM) &amp; FROG ({fmt_pct(frog['_opm'], True)} vs. {fmt_pct(frog['_fcfm'], True)})</div>
          </div>
        </div>
        <div style="flex:1; overflow:hidden;">
          <table class="tbl">
            <thead>
              <tr>
                <th>#</th>
                <th>Ticker</th>
                <th>Tier</th>
                <th class="num">SBC % Rev</th>
                <th class="num">GAAP OpM</th>
                <th class="num">Ex-SBC</th>
                <th class="num">FCFM</th>
                <th class="num">R40 OpInc</th>
              </tr>
            </thead>
            <tbody>
              {"".join(sbc_rows_html)}
            </tbody>
          </table>
        </div>
        <div class="footer-note">
          <span>Source: main_marts.mart_saas_efficiency_scorecard · TTM window = 2025Q4–2026Q3 · Outlier table = 2026Q3</span>
          <span>49 / 49 US-GAAP Peers</span>
        </div>
      </div>
    </div>
    """
    capture_png(html_page(body), os.path.join(OUT_DIR, "03-sbc-margin-quality-audit.png"))


def main():
    sc_rows = load_csv("mart_saas_efficiency_scorecard.csv")
    macro_rows = load_csv("fact_macro_monthly.csv")
    build_page1(sc_rows)
    build_page2(sc_rows, macro_rows)
    build_page3(sc_rows, load_csv("fact_financials_quarterly.csv"))
    print("All 3 report previews rendered successfully.")


if __name__ == "__main__":
    main()
