# Architecture Decision Records (ADR)

This document consolidates the architectural and implementation decisions of the Just Fast Food
pipeline, linking each decision to the exact code that enforces it, the alternatives rejected, what
breaks if it is changed, and how it evolves at higher scale.

## 1. Fixed 10-Day Reprocessing Window + Lag-Based Lookback Guard

- **Decision:** Every daily run for file date `ds` rebuilds `order_date` partitions in
  `[ds - 10, ds]` (`LOOKBACK_DAYS = 10`) using dbt incremental `delete+insert` on `order_date`
  (silver) and `date_key` (gold), guarded by a singular dbt test (`assert_lookback_window`) that
  fails the run if any `order_changes` row arrives more than 10 days after its order's date.
- **Implementation in code:**
  - `dags/jff_daily.py` (`LOOKBACK_DAYS = 10` at line 38; passed to `dbt seed/run/test` via `--vars`, `load_marts` via `--lookback-days`, and `publish_parquet.publish_window`).
  - `dbt/macros/bronze_path.sql` (`run_date_sql()` and `window_start_sql()` at lines 19–26).
  - `dbt/models/staging/stg_orders.sql` (reads all bronze Parquet files with no `<= run_date` upper bound, lines 3–6 and 23).
  - `dbt/models/silver/silver_orders.sql` (`incremental_strategy='delete+insert'`, `unique_key='order_date'`, lines 10–14; lower-bound pruning `where source_file_date >= window_start_sql()` at lines 19–21; output partition filter `where order_date between window_start_sql() and run_date_sql()` at lines 134–136).
  - `dbt/models/silver/silver_order_items.sql`, `dbt/models/silver/silver_order_changes.sql`, `dbt/models/gold/fact_order.sql`, `dbt/models/gold/fact_branch_day.sql` (same `delete+insert` strategy and window).
  - `dbt/tests/assert_lookback_window.sql` (checks `date_diff('day', order_date, source_file_date) > lookback_days` across full staging history, lines 12–31).
- **Why chosen:**
  - Late-arriving orders arrive in the next day's file (`D+1`) and refunds arrive up to 8 days after
    the order (`refund_max_lag_days: 7` plus intra-day timestamp spill). Ten days equals the 8-day
    observed maximum plus a 2-day safety margin.
  - Reading bronze with only a lower bound (`source_file_date >= window_start`) and no upper bound
    (`<= run_date`) makes every rebuilt partition a **pure function of bronze content**. Re-running
    an older date after newer files have landed reproduces the exact same late orders and refunds
    instead of dropping them.
- **Alternative rejected:** Dynamic affected-date detection (scanning incoming files to compute
  distinct affected `order_date` values before rebuilding). Rejected because it adds an extra
  pre-dbt join and failure mode on the critical path while saving negligible time at ~12k orders/day.
- **What breaks if changed:**
  - Removing the lookback window (processing only `order_date = ds`) silently drops `D-1` late
    orders and `D-8` refunds.
  - Adding an upper bound `source_file_date <= run_date` breaks idempotency when re-running a
    historical date after newer files exist.
  - Increasing `refund_max_lag_days` beyond 10 without raising `LOOKBACK_DAYS` causes
    `assert_lookback_window` to fail the DAG before `load_marts`, preventing silent corruption.
- **At 100x volume:** Rebuilding 11 partitions per run becomes expensive; switch to dynamic
  affected-date detection or merge-on-`order_id` in a multi-writer warehouse.

## 2. Single-Writer DuckDB with Three-Layer Concurrency Protection

- **Decision:** Silver and gold tables live in one persistent DuckDB file (`jff.duckdb` on a Docker
  named volume `jff_duckdb`), protected by three explicit concurrency barriers so two writers never
  touch the file at the same time.
- **Implementation in code:**
  - **Barrier 1 — DAG concurrency:** `max_active_runs=1` on `jff_daily` (`dags/jff_daily.py:75`).
  - **Barrier 2 — Airflow pool:** `DUCKDB_POOL = "duckdb_writer"` (`dags/jff_daily.py:36`) assigned to `ingest_bronze`, `dbt_run`, `dbt_test`, `load_marts`, and `publish_parquet` (`dags/jff_daily.py:91,115,124,132,138`).
  - **Barrier 3 — Read-only downstream readers & named volume:** `pipelines/load_marts.py:120` and `pipelines/publish_parquet.py:89` open `jff.duckdb` with `read_only=True`; `compose.yaml:48` places `DBT_DUCKDB_PATH=/opt/airflow/duckdb/jff.duckdb` on the WSL2 named volume `jff_duckdb` rather than a Windows `C:\` bind mount.
- **Why chosen:**
  - Peak synthetic volume is ~4–5 orders/second (~12k orders/day at 0.1 scale; ~120k/day at 1.0
    scale), so an embedded single-node analytical engine fits comfortably inside the 5,600 MB local
    stack budget without running a separate JVM cluster (Spark/Trino).
  - DuckDB enforces single-writer file locking; concurrent writers corrupt or fail on file locks, and
    cross-OS `C:\` bind mounts under WSL2 break POSIX file locking and permissions.
  - `jff.duckdb` is **disposable**: bronze Parquet on SeaweedFS is the replay source of truth, so
    deleting `jff.duckdb` and re-running the backfill rebuilds everything deterministically.
- **Alternative rejected:** Spark or Trino on containers (Trino alone was estimated at ~2.6 GB RAM,
  violating the 5.6 GB stack ceiling on a 7.6 GiB WSL2 VM) or Parquet as primary dbt external
  materialization (no built-in partition-level `delete+insert` incremental strategy without custom
  S3 prefix deletion).
- **At 100x volume (>1M orders/day):** Replace DuckDB with a multi-writer analytical warehouse
  (e.g., Snowflake, BigQuery, or Iceberg + Trino/Spark) while keeping dbt SQL models and tests
  unchanged, and switch Airflow from `LocalExecutor` to Celery or Kubernetes.

## 3. Bronze `all_varchar` Ingestion + Manifest-Last Sensor

- **Decision:** `ingest_bronze` reads every CSV column as text (`all_varchar = true`,
  `hive_partitioning = false`) and writes one Parquet file per entity per `source_file_date`,
  triggered only after `_manifests/dt=<ds>/manifest.json` appears.
- **Implementation in code:**
  - `dags/jff_daily.py:61-63,81-89` (`PythonSensor` in `reschedule` mode, 30s poke, 2h timeout).
  - `pipelines/ingest_bronze.py:124-133,179-201` (`_read_csv` and `_write_parquet`, appending `CAST('<ds>' AS DATE) AS source_file_date` and `_source_file`, with no ingestion wall-clock timestamp).
  - `pipelines/check_bronze.py:38-87` (blocks `dbt_run` unless `csv_rows == parquet_rows == manifest.rows`).
- **Why chosen:** Dirty upstream values (malformed numbers, null payments, unknown IDs) can never
  crash bronze ingestion; type casting and `dq_flags` are isolated in Silver. Omitting wall-clock
  timestamps ensures re-ingesting a day writes byte-identical Parquet. Waiting for `manifest.json`
  (written last) prevents ingesting half-written CSV files.
- **What breaks if changed:** Adding `CURRENT_TIMESTAMP` in bronze breaks byte-level
  reproducibility; skipping `check_bronze` allows truncated files to silently reach Silver.

## 4. Derived Parquet Publish Layer (`publish_parquet`)

- **Decision:** Silver and gold tables (`silver_orders`, `silver_order_items`, `fact_order`,
  `fact_order_item`) are mirrored to `s3://jff-lake/<layer>/<table>/order_date=YYYY-MM-DD/part.parquet`
  with zstd compression and deterministic `ORDER BY` after `dbt_test` and `load_marts`.
- **Implementation in code:** `pipelines/publish_parquet.py:52-66,120-167`.
- **Why chosen:** Satisfies partitioned lake storage (`order_date=...`) and replayable open-format
  exports without putting S3 partition management on the critical path of dbt incremental runs.
  Empty partitions explicitly delete stale S3 objects (`delete_object`) so deleted dates cannot
  linger in the lake.
- **At 100x volume:** Writing one object per table per day causes small-file overhead; switch to
  monthly partitions or an open table format (Iceberg) with compaction.

## 5. Single PostgreSQL Instance with Three Databases and Read-Only Role

- **Decision:** One `postgres:18.4` container (600 MB limit) hosts isolated databases (`airflow`,
  `metabase`, `analytics`, plus `analytics_public` for isolated Olist public validation), and Metabase
  queries both `analytics` and `analytics_public` exclusively through the `analytics_ro` role (`SELECT` only).
- **Implementation in code:**
  - `compose.yaml:61-110` (`postgres` and one-shot `postgres-ro` service).
  - `infra/postgres/create-analytics-ro.sh:17-35` (grants `CONNECT`, `USAGE`, `SELECT` on existing tables, plus `ALTER DEFAULT PRIVILEGES` for tables created later by `analytics`).
- **Why chosen:** Running three separate Postgres containers would waste RAM inside the 5.6 GB
  budget. Enforcing `analytics_ro` applies least privilege so the BI layer can never mutate marts.

## 6. Additive Marts and Transactional `DELETE` + `COPY`

- **Decision:** PostgreSQL marts store numerators and denominators (`net_amount`, `cogs_amount`,
  `commission_amount`, `completed_orders`, `total_orders`, `refunded_orders`, `cancelled_orders`)
  rather than pre-computed ratios, and `load_marts` replaces `[ds - lookback_days, ds]` across the six
  marts (including `mart_payment_day`) via `DELETE` + `COPY FROM STDIN` in one transaction per table,
  while syncing `dim_branch`, `dim_menu_item`, and `dim_promo` via `TRUNCATE` + `COPY` for human-readable
  Metabase labels.
- **Implementation in code:**
  - `pipelines/load_marts.py:48-109,133-141` (`replace_window`).
  - `dbt/models/marts/*.sql` and `dashboards/*/*.sql` (ratios computed as `sum(num)::numeric / nullif(sum(den), 0)`).
- **Why chosen:** Pre-computed daily rates cannot be averaged across days, branches, or channels
  without weighting bias. Performing `DELETE` + `COPY` in one transaction ensures Metabase never
  observes a partially wiped window while a backfill or daily run is refreshing.

## 7. Closed-Days Upper Bound on Refund Rate (`max(order_date) - 9`)

- **Decision:** The `Refund rate (closed days only)` card excludes the newest 9 order dates using
  `order_date <= (select max(order_date) from mart_sales_day_branch_channel) - 9`.
- **Implementation in code:** `dashboards/sales_overview/refund_rate.sql:1-14`.
- **Why chosen:** Refunds arrive up to 8 days after the order (plus intra-day timestamp spill,
  requiring a 9-day cutoff). Leaving the newest days open displays an apparent downward drop that is
  actually incomplete refund tail (verified in `docs/verification/T09-mentor-feedback.md`).

## 8. Explicit 5,600 MB Container Budget and DuckDB `1GB` / `2 Threads` Cap

- **Decision:** All six long-running containers have explicit memory limits summing to 5,600 MB
  (`postgres` 600, `seaweedfs` 600, `airflow-api-server` 600, `airflow-scheduler` 1700,
  `airflow-dag-processor` 500, `metabase` 1600 with `-Xmx768m`), and DuckDB is capped at
  `memory_limit='1GB'`, `threads=2`, with `temp_directory` on disk.
- **Implementation in code:** `compose.yaml`, `dbt/profiles.yml:10-18`, `pipelines/ingest_bronze.py:35-36,48-53`.
- **Why chosen:** Without an explicit cap, DuckDB defaults to claiming up to 80% of host/container
  visible RAM, which would OOM-kill `airflow-scheduler` alongside Airflow's Python worker inside
  1,700 MB on a ~7.6 GiB WSL2 VM.

## 9. Multi-Layer Idempotency Verified by MD5 Row Digests

- **Decision:** Every pipeline stage is safe to re-run for any historical date `ds`:
  1. `ingest_bronze`: overwrites the exact Parquet key deterministically (no runtime timestamps).
  2. `dbt`: `delete+insert` on `[ds - lookback_days, ds]` reading all bronze files from `window_start` onward.
  3. `load_marts`: `DELETE` + `COPY` in one transaction ordered by grain key.
  4. `publish_parquet`: deterministic `ORDER BY` overwrite + `delete_object` for empty partitions.
- **Why chosen:** Enables safe backfill, retry after transient failure, and full `jff.duckdb`
  rebuilds with zero duplicate rows.

## 10. Local Demo Security Boundaries and Supply-Chain Pinning

- **Decision:** All container ports bind to `127.0.0.1` (`compose.yaml`), all 9 services set
  `no-new-privileges:true`, secrets stay strictly in gitignored `.env` (`tools/check_secrets.py`
  scans full git history), and all Python packages/images are pinned to releases older than 14 days
  (`docs/versions.md`). Known base-image advisories (Airflow/Postgres OS packages documented in
  `docs/security.md`) are accepted strictly for loopback-only local demo with synthetic data and
  scheduled for patch review post-checkpoint.
