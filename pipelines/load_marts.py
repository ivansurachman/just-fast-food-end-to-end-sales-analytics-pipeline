"""Copy one window of every mart from DuckDB into PostgreSQL.

Runs as a plain module (no Airflow imports) with the dbt virtualenv, which has both `duckdb` and
`psycopg`:

    /opt/venvs/dbt/bin/python -m pipelines.load_marts --ds 2026-10-09 --lookback-days 10

For the window [ds - lookback_days, ds] each target table is emptied and refilled inside one
transaction, so re-running a date cannot change a mart (docs/pipeline-design.md section 5). The
connection comes from the standard PG* variables, which compose fills from .env; no credential is
written in the code.
"""

from __future__ import annotations

import argparse
import logging
import os
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Final

import duckdb
import psycopg

LOG = logging.getLogger(__name__)

DEFAULT_DUCKDB_PATH: Final = "/opt/airflow/duckdb/jff.duckdb"
DEFAULT_LOOKBACK_DAYS: Final = 10
SQL_FILE: Final = Path(__file__).parent / "sql" / "marts.sql"


@dataclass(frozen=True)
class Mart:
    """One mart table and the order of its columns in both stores."""

    name: str
    columns: tuple[str, ...]
    # ORDER BY of the read, so COPY receives the rows in a stable order.
    order_by: str

    @property
    def copy_sql(self) -> str:
        return f"copy {self.name} ({', '.join(self.columns)}) from stdin"


MARTS: Final = (
    Mart(
        name="mart_sales_day_branch_channel",
        columns=(
            "order_date",
            "branch_key",
            "channel_key",
            "total_orders",
            "completed_orders",
            "cancelled_orders",
            "refunded_orders",
            "gross_amount",
            "discount_amount",
            "net_amount",
            "cogs_amount",
            "commission_amount",
        ),
        order_by="order_date, branch_key, channel_key",
    ),
    Mart(
        name="mart_hourly",
        columns=(
            "order_date",
            "branch_key",
            "hour_local",
            "total_orders",
            "completed_orders",
        ),
        order_by="order_date, branch_key, hour_local",
    ),
    Mart(
        name="mart_item_day",
        columns=("order_date", "menu_item_key", "quantity", "line_amount", "line_cogs"),
        order_by="order_date, menu_item_key",
    ),
    Mart(
        name="mart_promo_day",
        columns=(
            "order_date",
            "promo_key",
            "channel_key",
            "order_count",
            "gross_amount",
            "discount_amount",
            "net_amount",
        ),
        order_by="order_date, promo_key, channel_key",
    ),
    Mart(
        name="mart_branch_coverage",
        columns=(
            "order_date",
            "branch_key",
            "is_expected",
            "orders_received",
            "late_arrival_orders",
            "completed_orders",
            "net_amount",
        ),
        order_by="order_date, branch_key",
    ),
    Mart(
        name="mart_payment_day",
        columns=(
            "order_date",
            "payment_method",
            "total_orders",
            "completed_orders",
            "net_amount",
        ),
        order_by="order_date, payment_method",
    ),
)


@dataclass(frozen=True)
class Dimension:
    """One lightweight reference table copied alongside marts for human-readable BI labels."""

    name: str
    columns: tuple[str, ...]
    order_by: str

    @property
    def copy_sql(self) -> str:
        return f"copy {self.name} ({', '.join(self.columns)}) from stdin"


DIMENSIONS: Final = (
    Dimension(
        name="dim_branch",
        columns=(
            "branch_key",
            "branch_code",
            "branch_name",
            "city",
            "region",
            "outlet_type",
            "size_tier",
        ),
        order_by="branch_key",
    ),
    Dimension(
        name="dim_menu_item",
        columns=("menu_item_key", "item_name", "category"),
        order_by="menu_item_key",
    ),
    Dimension(
        name="dim_promo",
        columns=("promo_key", "promo_name", "discount_type", "discount_value"),
        order_by="promo_key",
    ),
)


def window(ds: str, lookback_days: int) -> tuple[date, date]:
    """The closed window a run for file date `ds` rewrites."""
    run_date = date.fromisoformat(ds)
    return run_date - timedelta(days=lookback_days), run_date


def read_mart(duckdb_path: str, mart: Mart, start: date, end: date) -> list[tuple[object, ...]]:
    """Rows of one mart for the window, from the dbt database (opened read-only)."""
    con = duckdb.connect(duckdb_path, read_only=True)
    try:
        rows = con.execute(
            f"select {', '.join(mart.columns)} from {mart.name} "
            "where order_date between ? and ? "
            f"order by {mart.order_by}",
            [start, end],
        ).fetchall()
    finally:
        con.close()
    return rows


def replace_window(mart: Mart, rows: list[tuple[object, ...]], start: date, end: date) -> int:
    """Delete the window and copy the rows in, in one transaction. Returns the rows written."""
    with psycopg.connect("") as connection, connection.cursor() as cursor:
        cursor.execute(SQL_FILE.read_text(encoding="utf-8"))
        cursor.execute(f"delete from {mart.name} where order_date between %s and %s", (start, end))
        with cursor.copy(mart.copy_sql) as copy:
            for row in rows:
                copy.write_row(row)
    return len(rows)


def read_dimension(duckdb_path: str, dim: Dimension) -> list[tuple[object, ...]] | None:
    """Rows of one dimension table, or None if the DuckDB database does not carry it."""
    con = duckdb.connect(duckdb_path, read_only=True)
    try:
        exists = con.execute(
            "select 1 from information_schema.tables where table_name = ?", [dim.name]
        ).fetchone()
        if not exists:
            return None
        return con.execute(
            f"select {', '.join(dim.columns)} from {dim.name} order by {dim.order_by}"
        ).fetchall()
    finally:
        con.close()


def replace_dimension(dim: Dimension, rows: list[tuple[object, ...]]) -> int:
    """Truncate and reload one reference dimension inside a single PostgreSQL transaction."""
    with psycopg.connect("") as connection, connection.cursor() as cursor:
        cursor.execute(SQL_FILE.read_text(encoding="utf-8"))
        cursor.execute(f"truncate table {dim.name}")
        with cursor.copy(dim.copy_sql) as copy:
            for row in rows:
                copy.write_row(row)
    return len(rows)


def load_marts(
    ds: str,
    *,
    lookback_days: int = DEFAULT_LOOKBACK_DAYS,
    duckdb_path: str = DEFAULT_DUCKDB_PATH,
) -> dict[str, int]:
    """Load the window of every mart into PostgreSQL; returns the rows written per mart."""
    start, end = window(ds, lookback_days)
    written: dict[str, int] = {}
    for mart in MARTS:
        rows = read_mart(duckdb_path, mart, start, end)
        # An empty window still needs the DELETE (and the DDL), otherwise rows from an earlier run
        # linger in PostgreSQL. Never return early just because there is nothing new to load.
        if not rows:
            LOG.info(
                "%s has no rows for %s .. %s, only the window is replaced", mart.name, start, end
            )
        written[mart.name] = replace_window(mart, rows, start, end)
        LOG.info("%s: %s rows for %s .. %s", mart.name, written[mart.name], start, end)
    for dim in DIMENSIONS:
        dim_rows = read_dimension(duckdb_path, dim)
        if dim_rows is not None:
            count = replace_dimension(dim, dim_rows)
            LOG.info("%s: %s reference rows synced", dim.name, count)
    return written


def main(argv: list[str] | None = None) -> int:
    """CLI for the Airflow task and for a manual re-load."""
    parser = argparse.ArgumentParser(description="Load the mart windows into PostgreSQL.")
    parser.add_argument("--ds", required=True, help="run date, YYYY-MM-DD")
    parser.add_argument(
        "--lookback-days",
        type=int,
        default=DEFAULT_LOOKBACK_DAYS,
        help=f"window size in days (default {DEFAULT_LOOKBACK_DAYS})",
    )
    parser.add_argument(
        "--duckdb-path",
        default=os.environ.get("DBT_DUCKDB_PATH", DEFAULT_DUCKDB_PATH),
        help="DuckDB file written by dbt",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    written = load_marts(args.ds, lookback_days=args.lookback_days, duckdb_path=args.duckdb_path)
    LOG.info("done, %s", written)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
