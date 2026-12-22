"""Persist dbt SCD2 snapshot tables across ephemeral CI runs via Parquet state.

Commands:
    restore  Load data/snapshots/*.parquet into the DuckDB snapshots schema
             BEFORE dbt build so dbt snapshot diffs against prior history.
             No-ops cleanly when no prior state exists (first-ever run).
    export   Write snapshots.snap_* tables to data/snapshots/*.parquet plus
             snapshot_state.json (row counts, schema, SHA-256) AFTER dbt build.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from saas_benchmark.config import DATA_DIR, WAREHOUSE_PATH

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

SNAPSHOT_STATE_DIR = DATA_DIR / "snapshots"
SNAPSHOT_TABLES: tuple[str, ...] = ("snap_company_metadata", "snap_financial_revisions")
STATE_META = "snapshot_state.json"
SCD_COLUMNS = ("dbt_scd_id", "dbt_updated_at", "dbt_valid_from", "dbt_valid_to")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _columns(con: duckdb.DuckDBPyConnection, schema: str, table: str) -> list[tuple[str, str]]:
    return [
        (r[0], r[1])
        for r in con.execute(
            "select column_name, data_type from information_schema.columns "
            "where table_schema = ? and table_name = ? order by ordinal_position",
            [schema, table],
        ).fetchall()
    ]


def _existing_snapshot_tables(con: duckdb.DuckDBPyConnection) -> set[str]:
    return {
        r[0]
        for r in con.execute(
            "select table_name from information_schema.tables where table_schema = 'snapshots'"
        ).fetchall()
    }


def export_state(
    warehouse_path: Path = WAREHOUSE_PATH,
    state_dir: Path = SNAPSHOT_STATE_DIR,
) -> dict:
    """Export SCD2 snapshot tables to Parquet + metadata JSON. Idempotent overwrite."""
    state_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse_path), read_only=True)
    meta: dict = {
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "tables": {},
    }
    try:
        existing = _existing_snapshot_tables(con)
        for table in SNAPSHOT_TABLES:
            if table not in existing:
                raise RuntimeError(f"snapshots.{table} missing; run dbt build before export")
            out = state_dir / f"{table}.parquet"
            con.execute(
                f"COPY (SELECT * FROM snapshots.{table}) TO '{out.as_posix()}' (FORMAT PARQUET)"
            )
            rows = con.execute(f"SELECT COUNT(*) FROM snapshots.{table}").fetchone()[0]
            meta["tables"][table] = {
                "file": out.name,
                "rows": int(rows),
                "sha256": _sha256(out),
                "columns": [list(c) for c in _columns(con, "snapshots", table)],
            }
            logger.info("Exported snapshots.%s: %d rows -> %s", table, rows, out)
    finally:
        con.close()
    (state_dir / STATE_META).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def restore_state(
    warehouse_path: Path = WAREHOUSE_PATH,
    state_dir: Path = SNAPSHOT_STATE_DIR,
) -> dict[str, int]:
    """Restore SCD2 snapshot tables from Parquet. No-op if no prior state. Idempotent."""
    files = {t: state_dir / f"{t}.parquet" for t in SNAPSHOT_TABLES}
    present = {t: p for t, p in files.items() if p.exists() and p.stat().st_size > 0}
    if not present:
        logger.info("No prior SCD2 snapshot state in %s; first run, nothing to restore", state_dir)
        return {}
    if len(present) != len(SNAPSHOT_TABLES):
        missing = sorted(set(SNAPSHOT_TABLES) - set(present))
        raise RuntimeError(f"Partial snapshot state; missing Parquet for: {missing}")

    meta_path = state_dir / STATE_META
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}

    warehouse_path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(warehouse_path))
    restored: dict[str, int] = {}
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS snapshots")
        for table, path in present.items():
            expected = (meta.get("tables", {}).get(table) or {}).get("sha256")
            if expected and _sha256(path) != expected:
                raise RuntimeError(f"Checksum mismatch for {path.name}; refusing to restore")
            con.execute(
                f"CREATE OR REPLACE TABLE snapshots.{table} AS "
                f"SELECT * FROM read_parquet('{path.as_posix()}')"
            )
            cols = {c for c, _ in _columns(con, "snapshots", table)}
            missing_scd = [c for c in SCD_COLUMNS if c not in cols]
            if missing_scd:
                raise RuntimeError(f"snapshots.{table} restored without SCD columns {missing_scd}")
            restored[table] = int(
                con.execute(f"SELECT COUNT(*) FROM snapshots.{table}").fetchone()[0]
            )
            logger.info("Restored snapshots.%s: %d rows", table, restored[table])
    finally:
        con.close()
    return restored


def main() -> None:
    parser = argparse.ArgumentParser(description="Persist SCD2 snapshot state across runs.")
    parser.add_argument("command", choices=["restore", "export"])
    parser.add_argument("--warehouse", type=Path, default=WAREHOUSE_PATH)
    parser.add_argument("--state-dir", type=Path, default=SNAPSHOT_STATE_DIR)
    args = parser.parse_args()
    if args.command == "export":
        print(json.dumps(export_state(args.warehouse, args.state_dir), indent=2))
    else:
        print(json.dumps(restore_state(args.warehouse, args.state_dir), indent=2))


if __name__ == "__main__":
    main()
