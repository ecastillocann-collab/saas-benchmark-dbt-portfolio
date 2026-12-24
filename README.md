# Public Software & SaaS Margin & Efficiency Benchmark

Automated, zero-auth public-API analytics engineering warehouse built with **Python + DuckDB + dbt Core** (`dbt-duckdb`) that ingests live SEC EDGAR XBRL filings, FRED 10-Year Treasury yields (`DGS10`), and BLS Software Publishers employment (`CES5051320001`) + CPI-U (`CUUR0000SA0`), conforms drifting US-GAAP concepts, derives standalone quarters from 10-Q/10-K durations, normalizes fiscal calendars, tracks company and financial revisions via SCD Type 2 snapshots, and publishes a Kimball star schema + **Power BI (`PBIP` / TMDL) semantic model**.

## Operational Decision Question

> **Which public software and SaaS companies convert revenue into growth and operating margin most efficiently (Rule of 40, gross margin, R&D and SBC intensity), and how does peer-group efficiency shift across interest-rate regimes and sector employment cycles?**

## Power BI Report Previews

These images are **rendered from Gold data via `render_previews.py` (not Power BI screenshots)**. The PBIP report pages in `powerbi/SaaSBenchmark.Report/definition` contain the real Power BI visuals bound to the semantic model; their layout and some figures can differ from the previews.

All three previews are rendered directly from the verified Gold star-schema extracts (`data/gold/*.csv`) using an architectural light-canvas design system (`#F7F8FA` / `#FFFFFF`, deep navy `#0B192C`, royal blue `#1D4ED8`, teal `#0D9488`, coral `#DC2626`, amber `#D97706`). Executive snapshot visuals default to **`2026Q3`** (the latest complete 49/49 peer quarter; `2026Q4` contains early filers such as `ORCL` only).

### 1. Executive Rule of 40 Scorecard (`2026Q3`, 49 US-GAAP Peers)
*Cross-sectional Growth vs. GAAP Operating Margin quadrant with `x + y = 40%` boundary, calling out `PLTR` (142.76%), `APP` (133.72%), `MSFT` (68.56%), `ORCL` (64.39% OpInc / `-27.89%` CapEx-driven FCFM divergence), `FTNT` (54.38%), and Canadian benchmark `SHOP` (#11 · 46.76%), paired with the Top-Quartile leaderboard.*

![Executive Rule of 40 Scorecard](docs/images/01-executive-rule-of-40.png)

### 2. Rate-Regime Efficiency Shift (`2019Q1`–`2026Q3`)
*Structural rotation from ZIRP (`<2.0%` 10Y Treasury) to Higher-for-Longer (`>=3.5%`): peer median YoY revenue growth compressed **`-13.00 pp`** (30.36% → 17.36%) while median GAAP operating margin expanded **`+8.89 pp`** (-1.65% → +7.24%) and FCF margin rose **`+6.10 pp`** (17.31% → 23.41%), synchronized with BLS Software Publishers employment decelerating from **`+11.84%`** to **`+1.10%` YoY**.*

![Rate-Regime Efficiency Shift](docs/images/02-rate-regime-macro-shift.png)

### 3. SBC Drag & Margin Quality Audit (TTM `2025Q4`–`2026Q3`)
*Equity-dilution bridge across all five peer tiers contrasting GAAP Operating Margin against SBC % of revenue, Ex-SBC Operating Margin, and FCF Margin — highlighting Cloud & Security (`21.42%` SBC) vs. Hyperscale & Platform (`8.89%` SBC), highest-SBC outliers (`GTLB`, `SNOW`, `ZS`, `FROG`, `S`), and the verified dbt/pytest governance gate.*

![SBC Drag & Margin Quality Audit](docs/images/03-sbc-margin-quality-audit.png)

## Architecture

```mermaid
flowchart LR
    subgraph Sources["Live Zero-Auth Public APIs"]
        SEC["SEC EDGAR XBRL<br/>(Submissions, CompanyFacts, CY2025 Frames)"]
        FRED["FRED CSV<br/>(DGS10 Daily 10Y Treasury)"]
        BLS["BLS Public API v2<br/>(CES5051320001, CUUR0000SA0)"]
    end

    subgraph Bronze["Bronze Layer (Python)"]
        ING["src/saas_benchmark/ingest.py<br/>Rate-limited + SHA-256 Manifest"]
        RAW["DuckDB raw.*<br/>(_ingested_at_utc freshness)"]
    end

    subgraph DBT["dbt Core (dbt-duckdb)"]
        STG["staging/* (5 views)<br/>Typed dates, duration classification"]
        INT["intermediate/* (3 tables)<br/>XBRL tag conformer, 3M/YTD/Q4 derivation,<br/>period-midpoint calendar alignment"]
        SNAP["snapshots/* (2 SCD2)<br/>snap_company_metadata<br/>snap_financial_revisions"]
        MART["marts/* (6 Kimball tables)<br/>dim_company, dim_fiscal_period, dim_macro_month<br/>fact_financials_quarterly, fact_macro_monthly<br/>mart_saas_efficiency_scorecard"]
        TEST["dbt test (42 tests)<br/>Schema + Q1-Q4=FY + SEC Frames CY2025"]
    end

    subgraph Gold["Gold BI & Power BI PBIP"]
        OUT["data/gold/*.csv & *.parquet"]
        PBI["powerbi/SaaSBenchmark.pbip<br/>TMDL Star Schema + 70 Explicit DAX Measures"]
    end

    SEC & FRED & BLS --> ING --> RAW --> STG --> INT --> MART --> OUT --> PBI
    STG --> SNAP --> MART
    INT --> SNAP
    MART --> TEST
```

## Power BI Semantic Model (`PBIP` / TMDL & Explicit DAX)

Located in `powerbi/SaaSBenchmark.pbip` with source-controlled TMDL definitions (`SaaSBenchmark.SemanticModel/`), custom architectural theme (`theme-saas-benchmark-architectural.json`), and a standalone documented measure export (`powerbi/Measures.dax`):

- **Portable Parameterized Ingestion**: `DataFolder = "../data/gold"` expression in `definition/expressions.tmdl` binds all 6 Gold CSV extracts cleanly.
- **Clean Kimball Star Schema (5 Single-Direction Relationships, Zero Ambiguous Paths)**:
  - `dim_company[company_sk]` → `fact_financials_quarterly[company_sk]` & `mart_saas_efficiency_scorecard[company_sk]`
  - `dim_fiscal_period[calendar_quarter_key]` (sorted chronologically by `quarter_start_date`) → `fact_financials_quarterly[calendar_quarter_key]` & `mart_saas_efficiency_scorecard[calendar_quarter_key]`
  - `dim_macro_month[month_key]` (marked `dataCategory: Time`, sorted by `month_date`) → `fact_macro_monthly[month_key]`
- **Zero Implicit Measures**: Every numeric fact and mart column explicitly sets `summarizeBy: none`.
- **70 Explicit DAX Measures**: 28 analytical across 5 Display Folders, plus 42 Report Support (`_Measures.tmdl` & `powerbi/Measures.dax`):
  - `Rule of 40` (5): Rule of 40 (OpInc), Rule of 40 (FCF), FCF vs OpInc Spread (pp), Peers Passing Rule of 40 (OpInc), Rule of 40 Pass Rate % (OpInc)
  - `Growth & Profitability` (6): Total Revenue ($M), YoY Revenue Growth %, Gross Margin %, GAAP Operating Margin %, FCF Margin %, R&D % of Revenue
  - `SBC & Margin Quality` (5): SBC % of Revenue, Ex-SBC Operating Margin %, SBC Margin Drag (pp), TTM Median GAAP Op Margin %, TTM Median Ex-SBC Op Margin %
  - `Peer Benchmarking` (6): Peer Median Rule of 40 (OpInc & FCF), Peer Median YoY Growth %, Peer Median GAAP Op Margin %, Peer Median FCF Margin %, Peer Rank (Rule of 40)
  - `Macro & Rate Regimes` (6): FRED 10Y Treasury Yield %, BLS Software Emp YoY %, ZIRP Median YoY Growth %, Higher-for-Longer Median YoY Growth %, Rate-Regime Growth Delta (pp), Rate-Regime GAAP OpM Delta (pp)
- **Report Support measures** (42, in their own `Report Support` folder): KPI values, pills, supporting lines, SVG table bars, and conditional formatting used by the report pages.
- **PBIR Enhanced Report Format**: three pages in `SaaSBenchmark.Report/definition/`. `powerbi/scripts/validate_pbir.py` checks every file against its declared Microsoft JSON schema (needs `jsonschema`); it also runs `check_tmdl.py`, which catches unescaped quotes in TMDL properties. `powerbi/scripts/check_bindings.py` checks every field reference, layer and image against the TMDL model. `powerbi/scripts/check_visualtypes.py [--report DIR]` fails on visual types that are not built into Desktop and on query role names the visual type does not have; `--report` points it at any other PBIR report folder.
- **Reproducible Page Layout**: `powerbi/scripts/build_report_pages.py` writes every visual on the three pages from one set of grid constants, and `build_plot_background.py` draws the Rule of 40 zone behind the page 1 scatter. Change the layout there rather than in the generated `visual.json` files.

## Verified Live Run Metrics (Dec 22, 2026)

| Dimension / Check | Verified Result |
| --- | --- |
| **Included Peer Universe** | **49** US-GAAP public software/SaaS peers (including **SHOP**; **CFLT** excluded — absent from SEC active ticker map) |
| **Financial Quarter Coverage** | **2018Q1 – 2026Q4** (36 calendar quarters; 49/49 peers in every full quarter 2025Q3–2026Q3) |
| **Macro Coverage** | FRED `DGS10`: 1962-01-02 to 2026-12-18 (filtered to 2017+ in staging, 108 months 2018–2026 in marts); BLS `CES5051320001`: 2017-M01 to 2026-M10; BLS `CUUR0000SA0`: 2017-M01 to 2026-M11 |
| **Gold Star Schema Row Counts** | `dim_company`: **49** · `dim_fiscal_period`: **36** · `dim_macro_month`: **108** · `fact_financials_quarterly`: **1,583** · `fact_macro_monthly`: **108** · `mart_saas_efficiency_scorecard`: **1,583** |
| **SCD2 Snapshot Row Counts** | `snap_company_metadata`: **49** · `snap_financial_revisions`: **3,623** |
| **`dbt source freshness`** | **5 / 5 PASS** |
| **`dbt build` (Models + Snapshots + Tests)** | **58 / 58 PASS** (14 models, 2 snapshots, 42 tests, 0 warnings, 0 errors) |
| **`pytest -v`** | **21 / 21 PASS** (parsers, quarter derivation, fiscal alignment, Rule of 40 invariants, DuckDB/CSV/Parquet parity, SCD2 snapshot state persistence) |

## Repository Layout

- `src/saas_benchmark/config.py`: 50-ticker peer universe, peer-tier mapping, curated US-GAAP concept priority list.
- `src/saas_benchmark/ingest.py`: Idempotent Bronze fetcher (SEC rate-limited `<= 6.7 req/sec`, retry/backoff, SHA-256 manifest, DuckDB `raw.*` load).
- `src/saas_benchmark/export_gold.py`: Exports all 6 Kimball mart tables to `data/gold/*.csv` and `data/gold/*.parquet`.
- `dbt_project/`: Full `dbt Core` project (`staging`, `intermediate`, `snapshots`, `marts`, `tests`).
- `powerbi/`: Power BI `PBIP` + TMDL semantic model (`SaaSBenchmark.pbip`, `SaaSBenchmark.SemanticModel/`, `SaaSBenchmark.Report/`), `Measures.dax`, `theme-saas-benchmark-architectural.json`, and `scripts/` (page generator, preview renderer, validators).
- `docs/images/`: Publication-grade `1920x1080` report previews rendered directly from `data/gold/*.csv`.
- `tests/test_pipeline.py`: Automated unit and warehouse integration test suite.
- `.github/workflows/weekly-refresh.yml`: Weekly CI refresh and verification workflow.
- `docs/architecture-decisions.md`: Architectural trade-offs, XBRL conformance rules, duration derivation, SCD2 design, and scaling thresholds.
- `docs/decision.md`: Verified peer-group findings computed directly from `mart_saas_efficiency_scorecard` and `fact_macro_monthly`.

## Local Run Instructions

```bash
# 1. Create virtual environment and install dependencies
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python dbt-core dbt-duckdb duckdb pandas pyarrow requests pytest

# 2. Ingest live SEC EDGAR, FRED, and BLS data into Bronze + DuckDB raw.*
PYTHONPATH=src .venv/bin/python -m saas_benchmark.ingest --force

# 3. Verify source freshness and build all dbt models, snapshots, and tests
cd dbt_project
../.venv/bin/dbt source freshness --profiles-dir .
../.venv/bin/dbt build --profiles-dir .
cd ..

# 4. Export Gold CSV and Parquet extracts for Power BI
PYTHONPATH=src .venv/bin/python -m saas_benchmark.export_gold

# 5. Run automated pytest verification suite
PYTHONPATH=src .venv/bin/pytest -v

# 6. Regenerate 1920x1080 Power BI report preview PNGs from Gold CSVs
python3 powerbi/scripts/render_previews.py
```
