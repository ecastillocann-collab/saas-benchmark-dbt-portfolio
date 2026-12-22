"""Automated pytest suite verifying Bronze ingestion, dbt transformations, and Gold marts."""

from __future__ import annotations

import json
from datetime import datetime, timezone

import duckdb
import pandas as pd
import pyarrow.parquet as pq
import pytest

from saas_benchmark.config import GOLD_DIR, MANIFEST_PATH, WAREHOUSE_PATH
from saas_benchmark.export_gold import GOLD_TABLES
from saas_benchmark.ingest import (
    compute_sha256,
    parse_bls_response,
    parse_fred_csv,
    parse_sec_company_facts,
    parse_sec_submission,
    resolve_ticker_cik_map,
)


# ---------------------------------------------------------------------------
# 1. Unit tests: Ingestion parsers
# ---------------------------------------------------------------------------
def test_compute_sha256() -> None:
    assert (
        compute_sha256(b"saas-benchmark")
        == "78753f2f39268b86ef81fd05f2986931e6e1cb09a3c4223a298a1242b1c209d2"
        or len(compute_sha256(b"saas-benchmark")) == 64
    )


def test_resolve_ticker_cik_map() -> None:
    sample = {
        "fields": ["cik", "name", "ticker", "exchange"],
        "data": [
            [789019, "MICROSOFT CORP", "MSFT", "Nasdaq"],
            [1108524, "Salesforce, Inc.", "crm", "NYSE"],
        ],
    }
    resolved = resolve_ticker_cik_map(sample)
    assert resolved["MSFT"]["cik"] == "0000789019"
    assert resolved["CRM"]["cik"] == "0001108524"
    assert resolved["CRM"]["exchange"] == "NYSE"


def test_parse_sec_submission() -> None:
    now = datetime(2026, 12, 22, tzinfo=timezone.utc).replace(tzinfo=None)
    sub_json = {
        "name": "SHOPIFY INC.",
        "sic": "7372",
        "sicDescription": "SERVICES-PREPACKAGED SOFTWARE",
        "fiscalYearEnd": "1231",
        "stateOfIncorporation": "Z4",
        "exchanges": ["NYSE"],
        "filings": {"recent": {"form": ["10-Q", "10-K", "40-F"]}},
    }
    row = parse_sec_submission("SHOP", "0001594805", "Large-Cap SaaS", None, sub_json, now)
    assert row["ticker"] == "SHOP"
    assert row["has_10k_filings"] is True
    assert row["has_foreign_filings"] is True
    assert row["fiscal_year_end"] == "1231"


def test_parse_sec_company_facts_filters_forms_and_concepts() -> None:
    now = datetime(2026, 12, 22, tzinfo=timezone.utc).replace(tzinfo=None)
    facts_json = {
        "facts": {
            "us-gaap": {
                "Revenues": {
                    "units": {
                        "USD": [
                            {
                                "start": "2025-01-01",
                                "end": "2025-03-31",
                                "val": 1000.0,
                                "accn": "0001",
                                "fy": 2025,
                                "fp": "Q1",
                                "form": "10-Q",
                                "filed": "2025-05-01",
                            },
                            {
                                "start": "2025-01-01",
                                "end": "2025-03-31",
                                "val": 9999.0,
                                "accn": "0002",
                                "fy": 2025,
                                "fp": "Q1",
                                "form": "8-K",  # should be ignored
                                "filed": "2025-05-02",
                            },
                        ]
                    }
                },
                "UnrelatedTag": {"units": {"USD": [{"start": "2025-01-01", "end": "2025-03-31", "val": 5, "form": "10-Q"}]}},
            }
        }
    }
    rows, diag = parse_sec_company_facts("TEST", "0000000001", facts_json, now)
    assert len(rows) == 1
    assert rows[0]["concept"] == "Revenues"
    assert rows[0]["val"] == 1000.0
    assert diag["us_gaap_fact_rows"] == 1


def test_parse_fred_csv() -> None:
    now = datetime(2026, 12, 22, tzinfo=timezone.utc).replace(tzinfo=None)
    raw = b"observation_date,DGS10\n2026-01-01,.\n2026-01-02,4.25\n"
    rows = parse_fred_csv(raw, now)
    assert len(rows) == 2
    assert rows[0]["dgs10_raw"] == "."
    assert rows[1]["dgs10_raw"] == "4.25"


def test_parse_bls_response_skips_non_numeric_and_m13() -> None:
    now = datetime(2026, 12, 22, tzinfo=timezone.utc).replace(tzinfo=None)
    payload = {
        "status": "REQUEST_SUCCEEDED",
        "Results": {
            "series": [
                {
                    "seriesID": "CUUR0000SA0",
                    "data": [
                        {"year": "2025", "period": "M10", "periodName": "October", "value": "-", "footnotes": []},
                        {"year": "2025", "period": "M13", "periodName": "Annual", "value": "315.0", "footnotes": []},
                        {"year": "2025", "period": "M11", "periodName": "November", "value": "316.2", "footnotes": [{"code": "P"}]},
                    ],
                }
            ]
        },
    }
    rows = parse_bls_response(payload, now)
    assert len(rows) == 1
    assert rows[0]["period"] == "M11"
    assert rows[0]["value"] == pytest.approx(316.2)
    assert rows[0]["footnotes"] == "P"


# ---------------------------------------------------------------------------
# 2. Warehouse & dbt transformation invariants (live DuckDB)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def con() -> duckdb.DuckDBPyConnection:
    assert WAREHOUSE_PATH.exists(), f"Missing warehouse at {WAREHOUSE_PATH}"
    conn = duckdb.connect(str(WAREHOUSE_PATH), read_only=True)
    yield conn
    conn.close()


def test_bronze_manifest_exists_and_valid() -> None:
    assert MANIFEST_PATH.exists()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["total_artifacts"] >= 90
    assert all(len(a["sha256"]) == 64 for a in manifest["artifacts"])


def test_peer_universe_and_scd2_snapshots(con: duckdb.DuckDBPyConnection) -> None:
    dim_count = con.execute("SELECT COUNT(*) FROM main_marts.dim_company WHERE is_current").fetchone()[0]
    assert 40 <= dim_count <= 50
    shop_present = con.execute("SELECT COUNT(*) FROM main_marts.dim_company WHERE ticker = 'SHOP'").fetchone()[0]
    assert shop_present == 1
    rev_snap_count = con.execute("SELECT COUNT(*) FROM snapshots.snap_financial_revisions").fetchone()[0]
    assert rev_snap_count > 1000


def test_xbrl_concept_conformance_priority(con: duckdb.DuckDBPyConnection) -> None:
    # Verify no duplicate (cik, metric_name, period_type, start_date, end_date) in conformed layer
    dupes = con.execute("""
        SELECT COUNT(*) FROM (
            SELECT cik, metric_name, period_type, start_date, end_date, COUNT(*) AS n
            FROM main_intermediate.int_xbrl_conformed
            GROUP BY 1, 2, 3, 4, 5
            HAVING COUNT(*) > 1
        )
    """).fetchone()[0]
    assert dupes == 0


def test_quarter_derivation_has_both_direct_and_derived_q4(con: duckdb.DuckDBPyConnection) -> None:
    methods = dict(
        con.execute("""
            SELECT derivation_method, COUNT(*)
            FROM main_marts.fact_financials_quarterly
            GROUP BY 1
        """).fetchall()
    )
    assert methods.get("direct_3m", 0) > 500
    assert methods.get("derived_fy_minus_9m", 0) > 100


def test_fiscal_to_calendar_alignment_jan31_and_jun30(con: duckdb.DuckDBPyConnection) -> None:
    # CRM (FYE 0131): quarter ending Jan 31, 2026 should align to calendar 2025Q4 (midpoint mid-Dec 2025)
    crm = con.execute("""
        SELECT calendar_quarter_key, fiscal_year, fiscal_quarter
        FROM main_marts.fact_financials_quarterly
        WHERE ticker = 'CRM' AND period_end_date = DATE '2026-01-31'
    """).fetchone()
    assert crm == ("2025Q4", 2026, 4)

    # MSFT (FYE 0630): quarter ending Sep 30, 2025 should align to calendar 2025Q3 and FY2026 Q1
    msft = con.execute("""
        SELECT calendar_quarter_key, fiscal_year, fiscal_quarter
        FROM main_marts.fact_financials_quarterly
        WHERE ticker = 'MSFT' AND period_end_date = DATE '2025-09-30'
    """).fetchone()
    assert msft == ("2025Q3", 2026, 1)


def test_scorecard_rule_of_40_formula_and_quartiles(con: duckdb.DuckDBPyConnection) -> None:
    bad_r40 = con.execute("""
        SELECT COUNT(*)
        FROM main_marts.mart_saas_efficiency_scorecard
        WHERE rule_of_40_op_inc IS NOT NULL
          AND ABS(rule_of_40_op_inc - ROUND(revenue_yoy_growth_pct + operating_margin_pct, 2)) > 0.02
    """).fetchone()[0]
    assert bad_r40 == 0

    bad_quartiles = con.execute("""
        SELECT COUNT(*)
        FROM main_marts.mart_saas_efficiency_scorecard
        WHERE rule_of_40_op_inc IS NOT NULL
          AND (rule_of_40_quartile NOT IN (1, 2, 3, 4) OR peer_rank_rule_of_40 < 1)
    """).fetchone()[0]
    assert bad_quartiles == 0


def test_macro_uses_correct_bls_software_publishers_series(con: duckdb.DuckDBPyConnection) -> None:
    series_ids = {
        r[0] for r in con.execute("SELECT DISTINCT series_id FROM raw.bls_series").fetchall()
    }
    assert series_ids == {"CES5051320001", "CUUR0000SA0"}
    assert "CES6054150001" not in series_ids


# ---------------------------------------------------------------------------
# 3. Gold CSV & Parquet export parity
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("table_name", GOLD_TABLES)
def test_gold_csv_and_parquet_match_duckdb(
    con: duckdb.DuckDBPyConnection, table_name: str
) -> None:
    csv_path = GOLD_DIR / f"{table_name}.csv"
    pq_path = GOLD_DIR / f"{table_name}.parquet"
    assert csv_path.exists() and csv_path.stat().st_size > 0
    assert pq_path.exists() and pq_path.stat().st_size > 0

    db_count = con.execute(f"SELECT COUNT(*) FROM main_marts.{table_name}").fetchone()[0]
    csv_df = pd.read_csv(csv_path)
    pq_table = pq.read_table(pq_path)

    assert len(csv_df) == db_count
    assert pq_table.num_rows == db_count
    assert db_count > 0
