"""Export Kimball Gold mart tables from DuckDB to CSV and Parquet for Power BI / BI consumers."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import duckdb

from saas_benchmark.config import GOLD_DIR, WAREHOUSE_PATH

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

GOLD_TABLES: tuple[str, ...] = (
    "dim_company",
    "dim_fiscal_period",
    "dim_macro_month",
    "fact_financials_quarterly",
    "fact_macro_monthly",
    "mart_saas_efficiency_scorecard",
)


def export_gold_tables(
    warehouse_path: Path = WAREHOUSE_PATH,
    gold_dir: Path = GOLD_DIR,
) -> dict[str, dict[str, int]]:
    """Export all 6 Gold tables from main_marts to both .csv and .parquet."""
    gold_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse_path), read_only=True)
    counts: dict[str, dict[str, int]] = {}
    try:
        for table in GOLD_TABLES:
            fq_name = f"main_marts.{table}"
            csv_path = gold_dir / f"{table}.csv"
            pq_path = gold_dir / f"{table}.parquet"
            row_count = con.execute(f"SELECT COUNT(*) FROM {fq_name}").fetchone()[0]
            con.execute(
                f"COPY (SELECT * FROM {fq_name}) TO '{csv_path.as_posix()}' (HEADER, DELIMITER ',');"
            )
            con.execute(
                f"COPY (SELECT * FROM {fq_name}) TO '{pq_path.as_posix()}' (FORMAT PARQUET);"
            )
            counts[table] = {
                "rows": int(row_count),
                "csv_bytes": csv_path.stat().st_size,
                "parquet_bytes": pq_path.stat().st_size,
            }
            logger.info(
                "Exported %s: %d rows (CSV=%d bytes, Parquet=%d bytes)",
                table,
                row_count,
                counts[table]["csv_bytes"],
                counts[table]["parquet_bytes"],
            )
    finally:
        con.close()
    return counts


def main() -> None:
    counts = export_gold_tables()
    print(json.dumps(counts, indent=2))


if __name__ == "__main__":
    main()
