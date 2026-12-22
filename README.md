# Public Software & SaaS Margin & Efficiency Benchmark

Automated, zero-auth public-API analytics engineering warehouse built with **Python + DuckDB + dbt Core** (`dbt-duckdb`) that ingests live SEC EDGAR XBRL filings, FRED 10-Year Treasury yields (`DGS10`), and BLS Software Publishers employment (`CES5051320001`) + CPI-U (`CUUR0000SA0`), conforms drifting US-GAAP concepts, derives standalone quarters from 10-Q/10-K durations, normalizes fiscal calendars, tracks company and financial revisions via SCD Type 2 snapshots, and publishes a Kimball star schema for Power BI.

## Operational Decision Question

> **Which public software and SaaS companies convert revenue into growth and operating margin most efficiently (Rule of 40, gross margin, R&D and SBC intensity), and how does peer-group efficiency shift across interest-rate regimes and sector employment cycles?**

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

    subgraph Gold["Gold BI Extracts"]
        OUT["data/gold/*.csv & *.parquet<br/>Power BI PBIP/TMDL ready"]
    end

    SEC & FRED & BLS --> ING --> RAW --> STG --> INT --> MART --> OUT
    STG --> SNAP --> MART
    INT --> SNAP
    MART --> TEST
```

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
| **`pytest -v`** | **19 / 19 PASS** (parsers, quarter derivation, fiscal alignment, Rule of 40 invariants, DuckDB/CSV/Parquet parity) |

## Repository Layout

- `src/saas_benchmark/config.py`: 50-ticker peer universe, peer-tier mapping, curated US-GAAP concept priority list.
- `src/saas_benchmark/ingest.py`: Idempotent Bronze fetcher (SEC rate-limited `<= 6.7 req/sec`, retry/backoff, SHA-256 manifest, DuckDB `raw.*` load).
- `src/saas_benchmark/export_gold.py`: Exports all 6 Kimball mart tables to `data/gold/*.csv` and `data/gold/*.parquet`.
- `dbt_project/`: Full `dbt Core` project (`staging`, `intermediate`, `snapshots`, `marts`, `tests`).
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
```
