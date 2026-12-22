# Architecture Decision Record (ADR)

## 1. Warehouse Engine: DuckDB + dbt Core vs. Snowflake / Spark (FinOps Trade-Off)

- **Decision:** Run the entire analytical warehouse in-process on **DuckDB** (`data/warehouse.duckdb`) orchestrated by **dbt Core** (`dbt-duckdb`), exporting typed Parquet and CSV Gold tables for Power BI.
- **Why:**
  - **Data volume:** 49 companies x ~36 quarters x ~18 US-GAAP concepts = **57,100** raw fact rows, **18,663** conformed rows, and **1,583** mart rows. Total database footprint is < 25 MB.
  - **Cost & latency:** Full `dbt build` (14 models, 2 SCD2 snapshots, 42 tests) executes in **~2 seconds** at **$0 compute cost** on a single GitHub Actions runner or developer laptop. Provisioning Snowflake or Databricks/Spark for sub-100 MB batch datasets introduces cold-start overhead, cloud IAM sprawl, and recurring warehouse credits with zero analytical benefit.
  - **Portability:** All SQL transformations are standard ANSI/DuckDB SQL inside dbt models. Migrating to Snowflake, BigQuery, or Microsoft Fabric Warehouse requires swapping `profiles.yml` and minor date-arithmetic syntax — zero architectural rewrite.
- **Scaling Thresholds:** Move off single-node DuckDB when (a) raw XBRL scope expands to all ~10,000 SEC registrants with full footnote taxonomies (> 50M rows / > 50 GB), (b) concurrent multi-user BI DirectQuery exceeds single-file read concurrency, or (c) intraday streaming filings require sub-minute SLA ingestion.

## 2. XBRL Concept Conformance Priority Rules

Public software filers drift across US-GAAP taxonomy tags over time (e.g., ASC 606 transition from `SalesRevenueNet` to `RevenueFromContractWithCustomerExcludingAssessedTax`, or `Revenues` used by filers such as `SHOP`). `int_xbrl_conformed` resolves tags deterministically per `(cik, metric_name, period_type, start_date, end_date)` using `(concept_priority ASC, filed_date DESC, accn DESC)`:

| Canonical Metric | Tag Priority Order |
| --- | --- |
| `revenue` | 1. `RevenueFromContractWithCustomerExcludingAssessedTax` · 2. `Revenues` · 3. `SalesRevenueNet` · 4. `RevenueFromContractWithCustomerIncludingAssessedTax` · 5. `SalesRevenueServicesNet` |
| `gross_profit` | 1. `GrossProfit` (fallback in `int_fiscal_calendar_aligned`: `revenue - cogs`) |
| `cogs` | 1. `CostOfRevenue` · 2. `CostOfGoodsAndServicesSold` · 3. `CostOfServices` · 4. `CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization` |
| `operating_income` | 1. `OperatingIncomeLoss` |
| `rd_expense` | 1. `ResearchAndDevelopmentExpense` · 2. `ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost` |
| `sbc_expense` | 1. `ShareBasedCompensation` · 2. `AllocatedShareBasedCompensationExpense` |
| `operating_cash_flow` | 1. `NetCashProvidedByUsedInOperatingActivities` |
| `capex` | 1. `PaymentsToAcquirePropertyPlantAndEquipment` · 2. `PaymentsToAcquireProductiveAssets` |

## 3. Standalone 10-Q / 10-K Quarter Derivation & Real-World Edge Cases

SEC 10-Q filings report income-statement items as both standalone 3M and YTD (6M/9M), while cash-flow items (OCF, CapEx, SBC) are frequently YTD-only, and 10-K filings rarely report standalone Q4.

- **Duration buckets (`stg_sec_company_facts`):** `3M` (75–105 days), `6M` (165–195 days), `9M` (255–285 days), `FY` (345–385 days).
- **Date-anchored derivation (`int_quarterly_derived`):** Joins strictly on `(cik, metric_name, start_date, end_date)` rather than SEC's `fy` column (which stamps comparative prior-year rows with the current filing's `fy`):
  1. `direct_3m` (priority 1)
  2. `derived_6m_minus_3m`, `derived_9m_minus_6m`, `derived_fy_minus_9m` (priority 2)
  3. `derived_fy_minus_3q` fallback (priority 3)
- **Live edge cases discovered and encoded in SQL/tests:**
  1. **Mis-tagged Q4 full-year values (ORCL FY19–FY22):** Oracle's 10-K tagged full-year `Revenues` onto a Q4 3-month date range. Guarded in `int_quarterly_derived` by rejecting any `direct_3m` revenue row ending within 5 days of an `FY` end date whose value is `>= 90%` of full-year revenue, allowing `derived_fy_minus_9m` to resolve Q4 cleanly.
  2. **Discontinued-operations comparative restatements (SNPS FY2023, APP FY2024):** Later-year 10-Ks restated comparative full-year revenue to continuing operations after divestitures (Synopsys SIG, AppLovin Apps) without restating every historical 10-Q. Our singular reconciliation test (`assert_quarter_sum_reconciles_to_fy`) validates 100% of primary 10-K fiscal years filed within 120 days of fiscal year-end.
  3. **Canadian issuer US-GAAP transition (SHOP):** Shopify Inc. (`CIK 0001594805`) previously filed under MJDS (`40-F`) and now files US-GAAP `10-K`/`10-Q` covering FY2022–2026Q3 (208 fact rows), so it integrates cleanly into the 49-peer universe.
  4. **Delisted/inactive ticker (CFLT):** Confluent was absent from SEC's active `company_tickers_exchange.json` as of Dec 22, 2026 and was cleanly logged in `data/bronze/manifest.json` without failing ingestion.
  5. **BLS unreleased month placeholder (`'-'`):** BLS returned `'-'` for `CUUR0000SA0 2025 M10`; `parse_bls_response` skips non-numeric placeholders with an explicit warning.

## 4. Fiscal-to-Calendar Quarter Alignment

The 49 current peers in `main_marts.dim_company` use **10 distinct fiscal year-ends** (verified by query on Dec 22, 2026; counts sum to 49):

| Fiscal year-end (`MMDD`) | Peers | Tickers |
| --- | ---: | --- |
| `0130` | 1 | IOT |
| `0131` | 14 | ADSK, BOX, CRM, CRWD, DOCU, GTLB, MDB, OKTA, PATH, S, SNOW, VEEV, WDAY, ZM |
| `0430` | 1 | ESTC |
| `0531` | 1 | ORCL |
| `0630` | 4 | BILL, MSFT, PCTY, TEAM |
| `0731` | 4 | GWRE, INTU, PANW, ZS |
| `0930` | 1 | PTC |
| `1031` | 1 | SNPS |
| `1127` | 1 | ADBE |
| `1231` | 21 | APP, CDNS, DBX, DDOG, DOCN, FIVN, FROG, FTNT, HUBS, MANH, NET, NOW, PAYC, PCOR, PLTR, SHOP, TTD, TWLO, TYL, U, WK |
| **Total** | **49** | 10 distinct fiscal year-ends |

To enable apples-to-apples peer comparison and macro rate-regime joins:
- Each quarter is assigned to a `calendar_quarter_key` (`YYYYQ#`) using its **period midpoint** (`period_start_date + (end - start) / 2`).
- Example: Salesforce (`CRM`, FYE `0131`) Q4 ending `2026-01-31` has midpoint `2025-12-16` -> aligns to **`2025Q4`** while preserving `fiscal_year = 2026, fiscal_quarter = 4`.
- Example: Microsoft (`MSFT`, FYE `0630`) Q1 ending `2025-09-30` aligns to **`2025Q3`** with `fiscal_year = 2026, fiscal_quarter = 1`.
- 52/53-week calendar dates ending in the first 5 days of a month snap back 7 days when computing `fiscal_year`/`fiscal_quarter`.

## 5. SCD Type 2 Snapshot Design

- `snap_company_metadata` (`strategy='check'`, `unique_key='cik'`): tracks historical changes in company name, ticker, SIC, fiscal year-end, exchange, and peer tier; backs `dim_company` with surrogate key `company_sk = md5(cik || '|' || dbt_valid_from)` and `is_current` flag.
- `snap_financial_revisions` (`strategy='check'`, `unique_key='cik|metric_name|period_type|start_date|end_date'`): captures filed `revenue` and `operating_income` revisions across SEC accession numbers (`accn`, `filed_date`, `val`, `concept`) on every weekly refresh (3,623 baseline rows).

## 6. SCD2 Snapshot Persistence Across Weekly GitHub Actions Runs

**Problem:** Each GitHub Actions runner is ephemeral and rebuilds `data/warehouse.duckdb` from scratch, so without carry-over state `snapshots.snap_company_metadata` and `snapshots.snap_financial_revisions` would restart every week and lose `dbt_valid_from` / `dbt_valid_to` history.

**Persistence architecture (`src/saas_benchmark/snapshot_state.py`):**
1. **Download prior state:** the workflow lists the latest successful `weekly-refresh.yml` runs (`gh run list --workflow weekly-refresh.yml --status success`) and downloads the `scd2-snapshots` artifact from the newest run that has one (`gh run download <id> --name scd2-snapshots --dir data/snapshots`) using the built-in `GITHUB_TOKEN` (`permissions: actions: read, contents: read`). If no prior artifact exists (first-ever run, or retention lapse), the step logs that and continues.
2. **Restore (before `dbt build`):** `python -m saas_benchmark.snapshot_state restore` runs after Bronze ingestion. If `data/snapshots/snap_company_metadata.parquet` and `snap_financial_revisions.parquet` exist, it creates the `snapshots` schema and does `CREATE OR REPLACE TABLE snapshots.<t> AS SELECT * FROM read_parquet(...)`, preserving exact column types including `dbt_scd_id`, `dbt_updated_at`, `dbt_valid_from`, `dbt_valid_to`. It verifies the SHA-256 recorded in `snapshot_state.json`, fails on partial state, and no-ops cleanly when no state exists.
3. **`dbt snapshot`** then diffs fresh staging rows against the restored prior SCD2 tables: unchanged keys keep their original `dbt_valid_from`; changed keys close the prior row (`dbt_valid_to`) and open a new current row.
4. **Export + upload (after `dbt build`):** `python -m saas_benchmark.snapshot_state export` writes both snapshot tables to `data/snapshots/*.parquet` plus `snapshot_state.json` (row counts, column types, SHA-256), uploaded as artifact `scd2-snapshots` with `retention-days: 90`. Gold marts are uploaded as `gold-marts` (also 90 days).

**Why artifacts with 90-day retention instead of `actions/cache`:** GitHub evicts caches not accessed for 7 days, which races with a weekly cron (runs ~7 days apart, and any skipped/failed week pushes the gap past 7 days). Artifacts with `retention-days: 90` survive many missed weeks. State is kept out of git, so the repository gains no binary history bloat (~250 KB per artifact).

**Recovery behavior:** If the artifact chain is broken (e.g., > 90 days without a successful run, or manual artifact deletion), the next run logs "first run", initializes fresh SCD2 baselines, and resumes carrying state forward from there; earlier history is not reconstructed. Locally, running `export` after `dbt build` and `restore` before the next `dbt build` reproduces the same behavior. `tests/test_pipeline.py::test_scd2_history_persists_across_restore_and_mutation` proves it end-to-end: export -> restore into a fresh DuckDB (schema/types identical) -> rename one company -> `dbt build` -> the original row keeps its `dbt_valid_from`, is closed with `dbt_valid_to`, and a new current row opens (50 snapshot rows, 49 current).

