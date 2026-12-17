"""Run an isolated Olist public-dataset backfill into persistent storage and PostgreSQL.

    python tools/run_olist_backfill.py --from-date 2018-05-01 --to-date 2018-05-31
    python tools/run_olist_backfill.py --from-date 2018-06-01 --to-date 2018-06-30 --dry-run

Converts the requested date range from `data/public/olist/` to `data/public/olist-raw/`, uploads
daily partitions and dimensions to SeaweedFS `s3://jff-public-raw`, ensures PostgreSQL database
`analytics_public` and read-only grants for `analytics_ro`, migrates `/tmp/jff_olist.duckdb` into
persistent `/opt/airflow/duckdb/olist.duckdb` when needed, and executes:

    ingest_bronze -> check_bronze -> dbt seed/run/test -> load_marts -> publish_parquet

Main JFF demo buckets (`jff-raw`, `jff-lake`), `/opt/airflow/duckdb/jff.duckdb`, and database
`analytics` are never touched.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Final

import boto3
from botocore.exceptions import ClientError

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pipelines.adapters.olist_to_raw import (  # noqa: E402
    DEFAULT_OPEN_DATE,
    OLIST_FILES,
    convert_olist_to_raw,
    download_olist,
)

DEFAULT_SRC_DIR: Final = Path("data/public/olist")
DEFAULT_RAW_DIR: Final = Path("data/public/olist-raw")
DEFAULT_LOOKBACK_DAYS: Final = 10

OLIST_RAW_BUCKET: Final = "jff-public-raw"
OLIST_LAKE_BUCKET: Final = "jff-public-lake"
OLIST_DUCKDB_PATH: Final = "/opt/airflow/duckdb/olist.duckdb"
LEGACY_TMP_DUCKDB: Final = "/tmp/jff_olist.duckdb"
OLIST_PGDATABASE: Final = "analytics_public"
AIRFLOW_SERVICE: Final = "airflow-scheduler"
POSTGRES_SERVICE: Final = "postgres"
AIRFLOW_PYTHON: Final = "/home/airflow/.local/bin/python"
DBT_PYTHON: Final = "/opt/venvs/dbt/bin/python"
DBT_BIN: Final = "/opt/venvs/dbt/bin/dbt"


def load_dotenv(path: Path = REPO_ROOT / ".env") -> dict[str, str]:
    """Read simple KEY=VALUE lines without leaking values."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def expand_dates(from_date: str, to_date: str) -> list[str]:
    """Return inclusive ISO dates between `from_date` and `to_date`."""
    start = date.fromisoformat(from_date)
    end = date.fromisoformat(to_date)
    if end < start:
        raise ValueError(f"to-date {to_date} precedes from-date {from_date}")
    days: list[str] = []
    cur = start
    while cur <= end:
        days.append(cur.isoformat())
        cur += timedelta(days=1)
    return days


def anchor_dates(from_date: str, to_date: str, lookback_days: int) -> list[str]:
    """Dates covering `[from_date - lookback_days, to_date]` with step `lookback_days + 1`."""
    start = date.fromisoformat(from_date)
    end = date.fromisoformat(to_date)
    if end < start:
        raise ValueError(f"to-date {to_date} precedes from-date {from_date}")
    step = max(1, lookback_days + 1)
    anchors: list[str] = [start.isoformat()]
    cur = start
    while cur < end:
        cur = min(cur + timedelta(days=step), end)
        anchors.append(cur.isoformat())
    return anchors


def compose_exec_cmd(
    project: str | None,
    service: str,
    *args: str,
    env: dict[str, str] | None = None,
) -> list[str]:
    """Build a `podman compose exec -T` command with optional `-e` environment overrides."""
    cmd = ["podman", "compose"]
    if project:
        cmd += ["-p", project]
    cmd += ["exec", "-T"]
    for key, val in sorted((env or {}).items()):
        cmd += ["-e", f"{key}={val}"]
    cmd.append(service)
    cmd.extend(args)
    return cmd


def _run_cmd(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=False)
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()[-15:]
        msg = f"Command failed (exit {result.returncode}): {' '.join(cmd[:6])}"
        raise RuntimeError(msg + "\n" + "\n".join(detail))
    return result


def ensure_olist_csvs(src_dir: Path, *, skip_download: bool) -> None:
    missing = [f for f in OLIST_FILES if not (src_dir / f).is_file()]
    if not missing:
        return
    if skip_download:
        raise FileNotFoundError(f"Missing Olist CSVs in {src_dir}: {', '.join(missing)}")
    print(f"Downloading {len(missing)} missing Olist CSV(s) into {src_dir}...")
    download_olist(src_dir)


def upload_raw_to_seaweedfs(
    raw_dir: Path,
    dates: list[str],
    *,
    endpoint: str,
    access_key: str,
    secret_key: str,
) -> int:
    """Ensure isolated public buckets exist and upload dimensions + selected daily files."""
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )
    for bucket in (OLIST_RAW_BUCKET, OLIST_LAKE_BUCKET):
        try:
            client.head_bucket(Bucket=bucket)
        except ClientError:
            client.create_bucket(Bucket=bucket)

    to_upload: list[Path] = sorted((raw_dir / "dimensions").glob("*.csv"))
    for ds in dates:
        for rel in (
            f"orders/dt={ds}/orders.csv",
            f"order_items/dt={ds}/order_items.csv",
            f"order_changes/dt={ds}/order_changes.csv",
            f"_manifests/dt={ds}/manifest.json",
        ):
            candidate = raw_dir / rel
            if candidate.is_file():
                to_upload.append(candidate)

    for path in to_upload:
        key = path.relative_to(raw_dir).as_posix()
        client.upload_file(str(path), OLIST_RAW_BUCKET, key)
    return len(to_upload)


def ensure_analytics_public_db(project: str | None, env: dict[str, str]) -> None:
    """Create PostgreSQL `analytics_public` and grant SELECT to `analytics_ro` if missing."""
    pg_admin_pw = env["POSTGRES_PASSWORD"]
    pg_env = {"PGPASSWORD": pg_admin_pw}
    check = _run_cmd(
        compose_exec_cmd(
            project,
            POSTGRES_SERVICE,
            "psql",
            "-U",
            "postgres",
            "-d",
            "postgres",
            "-tAc",
            f"SELECT 1 FROM pg_database WHERE datname = '{OLIST_PGDATABASE}'",
            env=pg_env,
        )
    )
    if check.stdout.strip() != "1":
        _run_cmd(
            compose_exec_cmd(
                project,
                POSTGRES_SERVICE,
                "psql",
                "-U",
                "postgres",
                "-d",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f"CREATE DATABASE {OLIST_PGDATABASE} OWNER analytics;",
                env=pg_env,
            )
        )
    for stmt in (
        "GRANT USAGE ON SCHEMA public TO analytics_ro;",
        "GRANT SELECT ON ALL TABLES IN SCHEMA public TO analytics_ro;",
        "ALTER DEFAULT PRIVILEGES FOR ROLE analytics IN SCHEMA public "
        "GRANT SELECT ON TABLES TO analytics_ro;",
    ):
        _run_cmd(
            compose_exec_cmd(
                project,
                POSTGRES_SERVICE,
                "psql",
                "-U",
                "postgres",
                "-d",
                OLIST_PGDATABASE,
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                stmt,
                env=pg_env,
            )
        )


def migrate_tmp_duckdb_if_needed(project: str | None) -> None:
    """Copy legacy /tmp/jff_olist.duckdb into persistent volume if target does not exist yet."""
    script = (
        "import os, shutil; "
        f"src, dst = {LEGACY_TMP_DUCKDB!r}, {OLIST_DUCKDB_PATH!r}; "
        "migrated = not os.path.exists(dst) and os.path.exists(src); "
        "shutil.copy2(src, dst) if migrated else None; "
        "print('migrated' if migrated else 'kept')"
    )
    res = _run_cmd(compose_exec_cmd(project, AIRFLOW_SERVICE, AIRFLOW_PYTHON, "-c", script))
    if res.stdout.strip() == "migrated":
        print(f"Migrated {LEGACY_TMP_DUCKDB} -> {OLIST_DUCKDB_PATH} (persistent volume)")


def run_container_pipeline(
    project: str | None,
    dates: list[str],
    lookback_days: int,
) -> dict[str, str]:
    """Execute bronze ingest/check, dbt seed/run/test, load_marts, and publish_parquet."""
    olist_env = {
        "JFF_RAW_ROOT": f"s3://{OLIST_RAW_BUCKET}",
        "JFF_LAKE_ROOT": f"s3://{OLIST_LAKE_BUCKET}",
        "DBT_DUCKDB_PATH": OLIST_DUCKDB_PATH,
        "PGDATABASE": OLIST_PGDATABASE,
    }
    anchors = anchor_dates(dates[0], dates[-1], lookback_days)

    t0 = time.monotonic()
    for ds in dates:
        _run_cmd(
            compose_exec_cmd(
                project,
                AIRFLOW_SERVICE,
                AIRFLOW_PYTHON,
                "-m",
                "pipelines.ingest_bronze",
                "--ds",
                ds,
                env=olist_env,
            )
        )
        _run_cmd(
            compose_exec_cmd(
                project,
                AIRFLOW_SERVICE,
                AIRFLOW_PYTHON,
                "-m",
                "pipelines.check_bronze",
                "--ds",
                ds,
                env=olist_env,
            )
        )
    bronze_s = time.monotonic() - t0

    t1 = time.monotonic()
    _run_cmd(
        compose_exec_cmd(
            project,
            AIRFLOW_SERVICE,
            DBT_BIN,
            "seed",
            "--project-dir",
            "/opt/airflow/dbt",
            "--profiles-dir",
            "/opt/airflow/dbt",
            env=olist_env,
        )
    )
    for idx, ds in enumerate(dates, start=1):
        vars_json = f'{{"run_date": "{ds}", "lookback_days": {lookback_days}}}'
        _run_cmd(
            compose_exec_cmd(
                project,
                AIRFLOW_SERVICE,
                DBT_BIN,
                "run",
                "--project-dir",
                "/opt/airflow/dbt",
                "--profiles-dir",
                "/opt/airflow/dbt",
                "--vars",
                vars_json,
                env=olist_env,
            )
        )
        if idx % 10 == 0 or idx == len(dates):
            print(f"  dbt run progress: {idx}/{len(dates)} ({ds})", flush=True)

    test_res = _run_cmd(
        compose_exec_cmd(
            project,
            AIRFLOW_SERVICE,
            DBT_BIN,
            "test",
            "--project-dir",
            "/opt/airflow/dbt",
            "--profiles-dir",
            "/opt/airflow/dbt",
            "--vars",
            f'{{"run_date": "{dates[-1]}", "lookback_days": {lookback_days}}}',
            env=olist_env,
        )
    )
    dbt_summary = next(
        (line.strip() for line in reversed(test_res.stdout.splitlines()) if "Done." in line),
        "Done.",
    )
    dbt_s = time.monotonic() - t1

    t2 = time.monotonic()
    for ds in anchors:
        _run_cmd(
            compose_exec_cmd(
                project,
                AIRFLOW_SERVICE,
                DBT_PYTHON,
                "-m",
                "pipelines.load_marts",
                "--ds",
                ds,
                "--lookback-days",
                str(lookback_days),
                env=olist_env,
            )
        )
        _run_cmd(
            compose_exec_cmd(
                project,
                AIRFLOW_SERVICE,
                AIRFLOW_PYTHON,
                "-m",
                "pipelines.publish_parquet",
                "--ds",
                ds,
                "--lookback-days",
                str(lookback_days),
                env=olist_env,
            )
        )
    publish_s = time.monotonic() - t2

    return {
        "bronze_seconds": f"{bronze_s:.1f}",
        "dbt_seconds": f"{dbt_s:.1f}",
        "publish_seconds": f"{publish_s:.1f}",
        "dbt_test_summary": dbt_summary,
        "anchors_published": ",".join(anchors),
    }


def query_pg_range(project: str | None, env: dict[str, str]) -> str:
    res = _run_cmd(
        compose_exec_cmd(
            project,
            POSTGRES_SERVICE,
            "psql",
            "-U",
            "analytics_ro",
            "-d",
            OLIST_PGDATABASE,
            "-tAc",
            (
                "SELECT MIN(order_date), MAX(order_date), COUNT(*), "
                "COALESCE(SUM(completed_orders), 0), COALESCE(SUM(net_amount), 0) "
                "FROM mart_sales_day_branch_channel;"
            ),
            env={"PGPASSWORD": env["POSTGRES_ANALYTICS_RO_PASSWORD"]},
        )
    )
    return res.stdout.strip()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from-date", required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--to-date", required=True, help="End date (YYYY-MM-DD)")
    parser.add_argument("--src-dir", type=Path, default=DEFAULT_SRC_DIR)
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--open-date", default=DEFAULT_OPEN_DATE)
    parser.add_argument("--lookback-days", type=int, default=DEFAULT_LOOKBACK_DAYS)
    parser.add_argument("--project", default=None, help="Optional compose project name")
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    dates = expand_dates(args.from_date, args.to_date)
    anchors = anchor_dates(args.from_date, args.to_date, args.lookback_days)

    if args.dry_run:
        print(
            f"[dry-run] would process {len(dates)} day(s) ({dates[0]}..{dates[-1]}), "
            f"open_date={args.open_date}, lookback={args.lookback_days}, "
            f"duckdb={OLIST_DUCKDB_PATH}, pgdb={OLIST_PGDATABASE}, anchors={anchors}"
        )
        return 0

    env = {**load_dotenv(), **os.environ}
    src_dir = args.src_dir if args.src_dir.is_absolute() else REPO_ROOT / args.src_dir
    raw_dir = args.raw_dir if args.raw_dir.is_absolute() else REPO_ROOT / args.raw_dir

    ensure_olist_csvs(src_dir, skip_download=args.skip_download)
    summary = convert_olist_to_raw(
        src_dir,
        raw_dir,
        start_date=args.from_date,
        end_date=args.to_date,
        open_date=args.open_date,
    )
    print(
        f"Converted {summary['orders_written']} orders, {summary['order_items_written']} items, "
        f"{summary['order_changes_written']} changes across {len(dates)} day(s)"
    )

    s3_endpoint = env.get("JFF_S3_ENDPOINT_HOST", "http://localhost:8333")
    uploaded = upload_raw_to_seaweedfs(
        raw_dir,
        dates,
        endpoint=s3_endpoint,
        access_key=env["S3_ACCESS_KEY"],
        secret_key=env["S3_SECRET_KEY"],
    )
    print(f"Uploaded {uploaded} objects to s3://{OLIST_RAW_BUCKET}")

    ensure_analytics_public_db(args.project, env)
    migrate_tmp_duckdb_if_needed(args.project)
    timings = run_container_pipeline(args.project, dates, args.lookback_days)
    pg_stats = query_pg_range(args.project, env)

    print(
        f"Done Olist {dates[0]}..{dates[-1]} | bronze={timings['bronze_seconds']}s | "
        f"dbt={timings['dbt_seconds']}s | publish={timings['publish_seconds']}s"
    )
    print(f"dbt test: {timings['dbt_test_summary']}")
    print(f"PostgreSQL {OLIST_PGDATABASE} (min|max|rows|completed|net_centavos): {pg_stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
