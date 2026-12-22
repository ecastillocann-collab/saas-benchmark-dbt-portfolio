"""Idempotent Bronze ingestion for SEC EDGAR XBRL, FRED DGS10, and BLS Public API v2."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import requests

from saas_benchmark.config import (
    ALLOWED_FORMS,
    BLS_API_URL,
    BLS_END_YEAR,
    BLS_SERIES_IDS,
    BLS_START_YEAR,
    BRONZE_DIR,
    FRED_DGS10_URL,
    MANIFEST_PATH,
    PEER_UNIVERSE,
    SEC_COMPANYFACTS_URL,
    SEC_FRAMES_CY2025_URL,
    SEC_MIN_INTERVAL_SEC,
    SEC_SUBMISSIONS_URL,
    SEC_TICKERS_URL,
    SEC_USER_AGENT,
    US_GAAP_CONCEPTS,
    WAREHOUSE_PATH,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def compute_sha256(data: bytes) -> str:
    """Return hex SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()


class RateLimitedFetcher:
    """HTTP client with SEC-compliant User-Agent, rate limiting, and retry/backoff."""

    def __init__(self, min_interval_sec: float = SEC_MIN_INTERVAL_SEC) -> None:
        self.min_interval_sec = min_interval_sec
        self._last_sec_call = 0.0
        self.session = requests.Session()

    def _throttle_sec(self, url: str) -> None:
        if "sec.gov" not in url:
            return
        elapsed = time.monotonic() - self._last_sec_call
        if elapsed < self.min_interval_sec:
            time.sleep(self.min_interval_sec - elapsed)
        self._last_sec_call = time.monotonic()

    def get_bytes(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        max_retries: int = 4,
        timeout: int = 30,
    ) -> bytes:
        req_headers = dict(headers or {})
        if "sec.gov" in url:
            req_headers.setdefault("User-Agent", SEC_USER_AGENT)
            req_headers.setdefault("Accept-Encoding", "gzip, deflate")

        for attempt in range(max_retries):
            self._throttle_sec(url)
            try:
                resp = self.session.get(url, headers=req_headers, timeout=timeout)
                if resp.status_code == 200:
                    return resp.content
                if resp.status_code in (429, 500, 502, 503, 504):
                    wait = (2**attempt) * 1.0
                    logger.warning(
                        "HTTP %s for %s (attempt %d/%d); sleeping %.1fs",
                        resp.status_code,
                        url,
                        attempt + 1,
                        max_retries,
                        wait,
                    )
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
            except requests.RequestException as exc:
                if attempt == max_retries - 1:
                    raise
                wait = (2**attempt) * 1.0
                logger.warning("Request error for %s: %s; sleeping %.1fs", url, exc, wait)
                time.sleep(wait)
        raise RuntimeError(f"Failed to fetch {url} after {max_retries} attempts")

    def post_json_bytes(
        self,
        url: str,
        payload: dict[str, Any],
        max_retries: int = 4,
        timeout: int = 30,
    ) -> bytes:
        for attempt in range(max_retries):
            try:
                resp = self.session.post(url, json=payload, timeout=timeout)
                if resp.status_code == 200:
                    return resp.content
                if resp.status_code in (429, 500, 502, 503, 504):
                    wait = (2**attempt) * 1.0
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
            except requests.RequestException:
                if attempt == max_retries - 1:
                    raise
                time.sleep((2**attempt) * 1.0)
        raise RuntimeError(f"Failed to POST {url} after {max_retries} attempts")


def fetch_or_load_cached(
    local_path: Path,
    fetch_fn: Any,
    force: bool = False,
) -> tuple[bytes, bool]:
    """Fetch bytes via fetch_fn or load from cache if present and not forced."""
    local_path.parent.mkdir(parents=True, exist_ok=True)
    if local_path.exists() and not force and local_path.stat().st_size > 0:
        return local_path.read_bytes(), False
    raw_bytes = fetch_fn()
    local_path.write_bytes(raw_bytes)
    return raw_bytes, True


def resolve_ticker_cik_map(tickers_json: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Parse SEC company_tickers_exchange.json into uppercase ticker -> metadata."""
    fields = tickers_json.get("fields", [])
    rows = tickers_json.get("data", [])
    idx = {name: i for i, name in enumerate(fields)}
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        ticker = str(row[idx["ticker"]]).upper().strip()
        cik_int = int(row[idx["cik"]])
        cik10 = f"{cik_int:010d}"
        # Prefer primary listing if duplicate ticker exists
        if ticker not in result:
            result[ticker] = {
                "cik": cik10,
                "cik_int": cik_int,
                "name": str(row[idx["name"]]),
                "exchange": str(row[idx["exchange"]]) if row[idx["exchange"]] else None,
            }
    return result


def parse_sec_submission(
    ticker: str,
    cik10: str,
    peer_tier: str,
    exchange_fallback: str | None,
    sub_json: dict[str, Any],
    ingested_at: datetime,
) -> dict[str, Any]:
    """Extract typed company metadata row from SEC submissions JSON."""
    exchanges = sub_json.get("exchanges") or []
    exchange = next((e for e in exchanges if e), exchange_fallback)
    recent_forms = (sub_json.get("filings", {}).get("recent", {}).get("form")) or []
    has_10k = any(f in ("10-K", "10-K/A") for f in recent_forms)
    has_40f_or_20f = any(f in ("40-F", "20-F", "40-F/A", "20-F/A") for f in recent_forms)
    return {
        "cik": cik10,
        "ticker": ticker,
        "company_name": sub_json.get("name") or ticker,
        "sic": str(sub_json.get("sic") or ""),
        "sic_description": sub_json.get("sicDescription") or "",
        "fiscal_year_end": str(sub_json.get("fiscalYearEnd") or ""),
        "state_of_incorporation": sub_json.get("stateOfIncorporation") or "",
        "exchange": exchange or "",
        "peer_tier": peer_tier,
        "has_10k_filings": bool(has_10k),
        "has_foreign_filings": bool(has_40f_or_20f),
        "_ingested_at_utc": ingested_at,
    }


def parse_sec_company_facts(
    ticker: str,
    cik10: str,
    facts_json: dict[str, Any],
    ingested_at: datetime,
    concepts: tuple[str, ...] = US_GAAP_CONCEPTS,
    allowed_forms: tuple[str, ...] = ALLOWED_FORMS,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Extract curated US-GAAP USD duration facts for 10-K/10-Q filings + diagnostics."""
    facts_root = facts_json.get("facts") or {}
    taxonomies = sorted(facts_root.keys())
    us_gaap = facts_root.get("us-gaap") or {}

    rows: list[dict[str, Any]] = []
    matched_concepts: set[str] = set()

    for concept in concepts:
        concept_obj = us_gaap.get(concept)
        if not concept_obj:
            continue
        usd_items = (concept_obj.get("units") or {}).get("USD") or []
        for item in usd_items:
            form = item.get("form")
            if form not in allowed_forms:
                continue
            start_date = item.get("start")
            end_date = item.get("end")
            val = item.get("val")
            if not start_date or not end_date or val is None:
                continue
            matched_concepts.add(concept)
            rows.append(
                {
                    "cik": cik10,
                    "ticker": ticker,
                    "taxonomy": "us-gaap",
                    "concept": concept,
                    "unit": "USD",
                    "start_date": start_date,
                    "end_date": end_date,
                    "val": float(val),
                    "accn": item.get("accn") or "",
                    "fy": int(item["fy"]) if item.get("fy") is not None else None,
                    "fp": item.get("fp") or "",
                    "form": form,
                    "filed": item.get("filed") or "",
                    "frame": item.get("frame") or "",
                    "_ingested_at_utc": ingested_at,
                }
            )

    diag = {
        "ticker": ticker,
        "cik": cik10,
        "taxonomies": taxonomies,
        "us_gaap_fact_rows": len(rows),
        "matched_concepts": len(matched_concepts),
    }
    return rows, diag


def parse_sec_frames(
    frames_json: dict[str, Any],
    ingested_at: datetime,
) -> list[dict[str, Any]]:
    """Parse SEC XBRL Frames CY2025 revenue JSON into typed rows."""
    rows: list[dict[str, Any]] = []
    for item in frames_json.get("data") or []:
        cik_raw = item.get("cik")
        if cik_raw is None:
            continue
        rows.append(
            {
                "cik": f"{int(cik_raw):010d}",
                "entity_name": item.get("entityName") or "",
                "accn": item.get("accn") or "",
                "start_date": item.get("start") or "",
                "end_date": item.get("end") or "",
                "val": float(item["val"]) if item.get("val") is not None else None,
                "frame": frames_json.get("ccp") or "CY2025",
                "concept": frames_json.get("tag")
                or "RevenueFromContractWithCustomerExcludingAssessedTax",
                "_ingested_at_utc": ingested_at,
            }
        )
    return rows


def parse_fred_csv(csv_bytes: bytes, ingested_at: datetime) -> list[dict[str, Any]]:
    """Parse FRED DGS10 CSV into typed raw rows."""
    text = csv_bytes.decode("utf-8")
    reader = csv.DictReader(io.StringIO(text))
    rows: list[dict[str, Any]] = []
    for rec in reader:
        obs_date = (rec.get("observation_date") or rec.get("DATE") or "").strip()
        val_raw = (rec.get("DGS10") or "").strip()
        if not obs_date:
            continue
        rows.append(
            {
                "observation_date": obs_date,
                "dgs10_raw": val_raw,
                "_ingested_at_utc": ingested_at,
            }
        )
    return rows


def parse_bls_response(bls_json: dict[str, Any], ingested_at: datetime) -> list[dict[str, Any]]:
    """Parse BLS Public API v2 JSON response into typed rows."""
    if bls_json.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError(f"BLS API error: {bls_json.get('message')}")
    rows: list[dict[str, Any]] = []
    for series in (bls_json.get("Results") or {}).get("series") or []:
        series_id = series.get("seriesID") or ""
        for item in series.get("data") or []:
            period = item.get("period") or ""
            # Keep monthly periods M01..M12 (exclude M13 annual average)
            if not period.startswith("M") or period == "M13":
                continue
            footnotes = ",".join(
                fn.get("code", "")
                for fn in (item.get("footnotes") or [])
                if fn and fn.get("code")
            )
            raw_val = str(item.get("value") or "").strip()
            try:
                num_val = float(raw_val)
            except ValueError:
                logger.warning(
                    "Skipping non-numeric BLS value %r for %s %s %s",
                    raw_val,
                    series_id,
                    item.get("year"),
                    period,
                )
                continue
            rows.append(
                {
                    "series_id": series_id,
                    "year": int(item["year"]),
                    "period": period,
                    "period_name": item.get("periodName") or "",
                    "value": num_val,
                    "footnotes": footnotes,
                    "_ingested_at_utc": ingested_at,
                }
            )
    return rows


def run_ingestion(force: bool = False) -> dict[str, Any]:
    """Execute full idempotent Bronze ingestion and load DuckDB raw schema."""
    BRONZE_DIR.mkdir(parents=True, exist_ok=True)
    fetcher = RateLimitedFetcher()
    ingested_at = datetime.now(timezone.utc).replace(tzinfo=None)
    manifest_entries: list[dict[str, Any]] = []

    def record_manifest(source: str, url: str, path: Path, raw: bytes, fetched: bool) -> None:
        manifest_entries.append(
            {
                "source": source,
                "url": url,
                "local_path": str(path.relative_to(BRONZE_DIR.parent.parent)),
                "sha256": compute_sha256(raw),
                "bytes": len(raw),
                "fetched_live": fetched,
                "ingested_at_utc": ingested_at.isoformat() + "Z",
            }
        )

    # 1. SEC Ticker -> CIK Map
    tickers_path = BRONZE_DIR / "sec" / "company_tickers_exchange.json"
    tickers_bytes, fetched = fetch_or_load_cached(
        tickers_path,
        lambda: fetcher.get_bytes(SEC_TICKERS_URL),
        force=force,
    )
    record_manifest("sec_tickers", SEC_TICKERS_URL, tickers_path, tickers_bytes, fetched)
    ticker_map = resolve_ticker_cik_map(json.loads(tickers_bytes))

    # 2. SEC Submissions + CompanyFacts for peer universe
    submissions_rows: list[dict[str, Any]] = []
    facts_rows: list[dict[str, Any]] = []
    peer_diagnostics: list[dict[str, Any]] = []
    unresolved_tickers: list[str] = []

    for ticker, peer_tier in PEER_UNIVERSE.items():
        meta = ticker_map.get(ticker)
        if not meta:
            logger.warning("Ticker %s not found in SEC ticker map; skipping", ticker)
            unresolved_tickers.append(ticker)
            continue

        cik10 = meta["cik"]
        sub_url = SEC_SUBMISSIONS_URL.format(cik10=cik10)
        sub_path = BRONZE_DIR / "sec" / "submissions" / f"CIK{cik10}.json"
        sub_bytes, sub_fetched = fetch_or_load_cached(
            sub_path,
            lambda u=sub_url: fetcher.get_bytes(u),
            force=force,
        )
        record_manifest(f"sec_submission_{ticker}", sub_url, sub_path, sub_bytes, sub_fetched)
        sub_json = json.loads(sub_bytes)

        cf_url = SEC_COMPANYFACTS_URL.format(cik10=cik10)
        cf_path = BRONZE_DIR / "sec" / "companyfacts" / f"CIK{cik10}.json"
        cf_bytes, cf_fetched = fetch_or_load_cached(
            cf_path,
            lambda u=cf_url: fetcher.get_bytes(u),
            force=force,
        )
        record_manifest(f"sec_companyfacts_{ticker}", cf_url, cf_path, cf_bytes, cf_fetched)
        cf_json = json.loads(cf_bytes)

        sub_row = parse_sec_submission(
            ticker=ticker,
            cik10=cik10,
            peer_tier=peer_tier,
            exchange_fallback=meta.get("exchange"),
            sub_json=sub_json,
            ingested_at=ingested_at,
        )
        company_fact_rows, diag = parse_sec_company_facts(
            ticker=ticker,
            cik10=cik10,
            facts_json=cf_json,
            ingested_at=ingested_at,
        )
        diag["has_10k_filings"] = sub_row["has_10k_filings"]
        diag["has_foreign_filings"] = sub_row["has_foreign_filings"]
        diag["fiscal_year_end"] = sub_row["fiscal_year_end"]
        peer_diagnostics.append(diag)

        # Only include companies with valid US-GAAP 10-K/10-Q facts in the benchmark
        if company_fact_rows:
            submissions_rows.append(sub_row)
            facts_rows.extend(company_fact_rows)
        else:
            logger.warning(
                "Ticker %s (CIK %s) has 0 US-GAAP 10-K/10-Q facts (taxonomies=%s, foreign=%s); excluded",
                ticker,
                cik10,
                diag["taxonomies"],
                diag["has_foreign_filings"],
            )

    # 3. SEC XBRL Frames CY2025
    frames_path = BRONZE_DIR / "sec" / "frames_cy2025.json"
    frames_bytes, frames_fetched = fetch_or_load_cached(
        frames_path,
        lambda: fetcher.get_bytes(SEC_FRAMES_CY2025_URL),
        force=force,
    )
    record_manifest(
        "sec_frames_cy2025", SEC_FRAMES_CY2025_URL, frames_path, frames_bytes, frames_fetched
    )
    frames_rows = parse_sec_frames(json.loads(frames_bytes), ingested_at)

    # 4. FRED DGS10
    fred_path = BRONZE_DIR / "fred" / "dgs10.csv"
    fred_bytes, fred_fetched = fetch_or_load_cached(
        fred_path,
        lambda: fetcher.get_bytes(FRED_DGS10_URL),
        force=force,
    )
    record_manifest("fred_dgs10", FRED_DGS10_URL, fred_path, fred_bytes, fred_fetched)
    fred_rows = parse_fred_csv(fred_bytes, ingested_at)

    # 5. BLS Public API v2
    bls_path = BRONZE_DIR / "bls" / "bls_series.json"
    bls_payload = {
        "seriesid": BLS_SERIES_IDS,
        "startyear": BLS_START_YEAR,
        "endyear": BLS_END_YEAR,
    }
    bls_bytes, bls_fetched = fetch_or_load_cached(
        bls_path,
        lambda: fetcher.post_json_bytes(BLS_API_URL, bls_payload),
        force=force,
    )
    record_manifest("bls_series", BLS_API_URL, bls_path, bls_bytes, bls_fetched)
    bls_rows = parse_bls_response(json.loads(bls_bytes), ingested_at)

    # Write manifest
    manifest_obj = {
        "generated_at_utc": ingested_at.isoformat() + "Z",
        "total_artifacts": len(manifest_entries),
        "unresolved_tickers": unresolved_tickers,
        "peer_diagnostics": peer_diagnostics,
        "artifacts": manifest_entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest_obj, indent=2), encoding="utf-8")

    # Load into DuckDB raw schema
    WAREHOUSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE_PATH))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")

        df_sub = pd.DataFrame(submissions_rows)
        df_facts = pd.DataFrame(facts_rows)
        df_frames = pd.DataFrame(frames_rows)
        df_fred = pd.DataFrame(fred_rows)
        df_bls = pd.DataFrame(bls_rows)

        con.execute("CREATE OR REPLACE TABLE raw.sec_submissions AS SELECT * FROM df_sub;")
        con.execute("CREATE OR REPLACE TABLE raw.sec_company_facts AS SELECT * FROM df_facts;")
        con.execute("CREATE OR REPLACE TABLE raw.sec_frames_cy2025 AS SELECT * FROM df_frames;")
        con.execute("CREATE OR REPLACE TABLE raw.fred_dgs10 AS SELECT * FROM df_fred;")
        con.execute("CREATE OR REPLACE TABLE raw.bls_series AS SELECT * FROM df_bls;")
    finally:
        con.close()

    summary = {
        "included_peers": len(submissions_rows),
        "unresolved_tickers": unresolved_tickers,
        "excluded_no_us_gaap": [
            d["ticker"] for d in peer_diagnostics if d["us_gaap_fact_rows"] == 0
        ],
        "sec_submissions_rows": len(submissions_rows),
        "sec_company_facts_rows": len(facts_rows),
        "sec_frames_cy2025_rows": len(frames_rows),
        "fred_dgs10_rows": len(fred_rows),
        "bls_series_rows": len(bls_rows),
        "manifest_artifacts": len(manifest_entries),
    }
    logger.info("Bronze ingestion complete: %s", json.dumps(summary))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest SEC EDGAR, FRED, and BLS into Bronze.")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-fetch all artifacts from live APIs even if cached locally.",
    )
    args = parser.parse_args()
    run_ingestion(force=args.force)


if __name__ == "__main__":
    main()
