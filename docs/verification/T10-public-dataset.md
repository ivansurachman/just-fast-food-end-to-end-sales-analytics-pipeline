# T10 Verification — Public Dataset E2E Validation (Olist Brazilian E-Commerce)

Date: 2026-12-17  
Branch: `task/T10-mentor-review-followup`  
Status: **PASSED** (isolated end-to-end pipeline + idempotency + main-stack non-regression)

## 1. Objective & Isolation Boundary

Validate that the Just Fast Food (JFF) batch pipeline (`CSV -> Bronze Parquet -> DuckDB/dbt Silver & Gold -> PostgreSQL Marts -> Published Gold Parquet`) operates cleanly on an external real-world public dataset without changing generator output, sample data, or existing demo databases/buckets.

Isolated targets used for this run:
- Raw CSV staging: `data/public/olist/` & `data/public/olist-raw/` (gitignored via `/data/`)
- SeaweedFS buckets: `jff-public-raw` (`124` objects) and `jff-public-lake` (`214` objects)
- DuckDB file inside `jff_airflow-scheduler_1`: `/tmp/jff_olist.duckdb`
- PostgreSQL database: `analytics_public` (owner `analytics`, `SELECT` + `ALTER DEFAULT PRIVILEGES` granted to `analytics_ro`)
- Main JFF demo stack (`jff-raw`, `jff-lake`, `/opt/airflow/duckdb/jff.duckdb`, PostgreSQL database `analytics`) kept untouched.

## 2. Source-Agnostic dbt & Adapter Changes

- `dbt/models/gold/schema.yml`: removed hardcoded 5-channel `accepted_values` list on `dim_channel.channel_key` while keeping `unique`, `not_null`, and `relationships` FK integrity checks.
- `dbt/seeds/payment_method_map.csv`: added Olist payment types (`credit_card -> card`, `debit_card -> card`, `boleto -> boleto`, `voucher -> voucher`).
- `dbt/models/silver/schema.yml`: extended `silver_orders.payment_method` `accepted_values` with `boleto` and `voucher`.
- `pipelines/adapters/olist_to_raw.py` + `pipelines/tests/test_olist_adapter.py`: deterministic adapter translating Olist CSV schemas into the JFF raw CSV contract (dimensions, daily `orders.csv`, `order_items.csv`, and `order_changes.csv` partitioned by `date=YYYY-MM-DD`).

## 3. Public Dataset Ingestion & Conversion

Downloaded 6 official CSVs from `https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets/`:

| File | Size (bytes) |
|---|---:|
| `olist_orders_dataset.csv` | 17,654,914 |
| `olist_order_items_dataset.csv` | 15,007,623 |
| `olist_order_payments_dataset.csv` | 5,647,783 |
| `olist_products_dataset.csv` | 2,379,446 |
| `olist_sellers_dataset.csv` | 163,589 |
| `product_category_name_translation.csv` | 2,613 |

Converted 30-day window `2018-04-01` .. `2018-04-30` via `python -m pipelines.adapters.olist_to_raw`:

- `orders_written`: `6939`
- `order_items_written`: `7975`
- `order_changes_written`: `15`
- `branches`: `3096`
- `menu_items`: `32951`
- `channels`: `1`
- `late_arrival_orders`: `1376`
- `canceled_refunds`: `15`
- `unavailable_cancelled`: `5`
- `itemless_orders`: `5`
- `gross_mismatch_candidates`: `6797`

## 4. End-to-End Execution & Timings

Executed all 30 daily runs (`2018-04-01` .. `2018-04-30`) inside `jff_airflow-scheduler_1` (`DBT_DUCKDB_PATH=/tmp/jff_olist.duckdb`, `PGDATABASE=analytics_public`):

| Stage | Scope | Result & Timing |
|---|---|---|
| `ingest_bronze` + `check_bronze` | 30 days (`2018-04-01`..`2018-04-30`) | **PASS** all 30 days in `24.5s` |
| `dbt seed` + 30 incremental `dbt run` + `dbt test` | 10-day lookback incremental window | **PASS** in `288.3s` (`PASS=48 WARN=0 ERROR=0 SKIP=0 NO-OP=0 TOTAL=48`) |
| `load_marts` + `publish_parquet` | PG `analytics_public` & SeaweedFS `jff-public-lake` | **PASS** (`214` objects published in `jff-public-lake`) |
| `analytics_ro` read verification | Query `mart_sales_day_branch_channel` on `analytics_public` | **PASS** (`4847\|99359298`) |

### Observed Data Quality & Business Breakdown (Olist Gold/Silver)

- `silver_orders` `dq_flags`: `gross_mismatch: 6797`, `payment_variant: 5537`, `late_arrival: 1376`
- `fact_order` `status_final` (centavos):
  - `completed`: `6919` orders (`net_amount` sum `99359298`)
  - `refunded`: `15` orders (`305477`)
  - `cancelled`: `5` orders (`103242`)
- `fact_order` `payment_method`: `card: 5537`, `boleto: 1287`, `voucher: 115`

## 5. DuckDB vs PostgreSQL Parity & Re-Run Idempotency

Verified row counts and MD5 digests across DuckDB (`/tmp/jff_olist.duckdb`) and PostgreSQL (`analytics_public`) after the initial 30-day run, and again after re-running middle date `2018-04-15` (`dbt run` + `dbt test` `PASS=48` + `load_marts` + `publish_parquet`):

| Table / Mart | Layer | Row Count (Before = After) | MD5 (DuckDB Before = After = PG) |
|---|---|---:|---|
| `silver_orders` | Silver | `6939` | `c737b8b7208fe7673cb814e62d869832` |
| `silver_order_items` | Silver | `7975` | `156373d7d0ae329a424b7f84f4cb5734` |
| `silver_order_changes` | Silver | `15` | `73581c1e2c187c3949822757df89d573` |
| `fact_order` | Gold | `6939` | `a9dd8fbde7fdd13dd6acde0dc1416342` |
| `fact_order_item` | Gold | `7975` | `c450af0378c075b6e6077c6c3f7b3e94` |
| `fact_branch_day` | Gold | `92880` | `f7197795dea4873d4bf9f0c8e05f5e1c` |
| `mart_sales_day_branch_channel` | Mart (DuckDB & PG) | `4847` | `2a862ec748d12c9fb73bcbff388b6c68` |
| `mart_hourly` | Mart (DuckDB & PG) | `6706` | `5008010668d682a724ce3ed9158cf8c4` |
| `mart_item_day` | Mart (DuckDB & PG) | `6631` | `d982fc7036c4c3dda13de19ef930f525` |
| `mart_promo_day` | Mart (DuckDB & PG) | `30` | `71067d3429ff94c0d97838e8b0eef0ee` |
| `mart_branch_coverage` | Mart (DuckDB & PG) | `92880` | `ee5b289063ffdd18477d5573d5af5703` |

## 6. Main Stack Non-Regression & Host Checks

| Check | Output | Verdict |
|---|---|---|
| PG `analytics` `mart_sales_day_branch_channel` | `27410\|49\|2026-11-17` | **PASS** (untouched) |
| PG `analytics` `mart_branch_coverage` | `5760` | **PASS** (untouched) |
| Main DuckDB (`/opt/airflow/duckdb/jff.duckdb`) `dbt seed` | `12` rows (`PASS=1`) | **PASS** |
| Main DuckDB `dbt test` (`run_date=2026-11-17, lookback_days=10`) | `Done. PASS=48 WARN=0 ERROR=0 SKIP=0 NO-OP=0 TOTAL=48` | **PASS** |
| Host `ruff check .` | `All checks passed!` | **PASS** |
| Host `ruff format --check .` | `70 files already formatted` | **PASS** |
| Host `mypy` | `Success: no issues found in 27 source files` | **PASS** |
| Host `pytest -q` | `53 passed, 3 skipped in 6.22s` (3 S3 tests skipped without exported creds) | **PASS** (unit scope) |

## 7. Multi-Month Continuation (May 2018) & Persistent Backfill CLI

Added `tools/run_olist_backfill.py` and stabilized `DEFAULT_OPEN_DATE = "2016-09-01"` in `pipelines/adapters/olist_to_raw.py` so incremental continuation across additional Olist months/years preserves earlier `fact_branch_day` rows and writes to persistent `/opt/airflow/duckdb/olist.duckdb`.

Executed May 2018 continuation (`2018-05-01` .. `2018-05-31`):
```powershell
.venv\Scripts\python.exe tools/run_olist_backfill.py --from-date 2018-05-01 --to-date 2018-05-31
```

Observed results:
- Converted `6873` orders, `7925` items, `24` order changes across `31` days (`128` objects uploaded to `s3://jff-public-raw`)
- Migrated `/tmp/jff_olist.duckdb` -> `/opt/airflow/duckdb/olist.duckdb` inside persistent volume
- Stage timings: `bronze=155.6s`, `dbt=375.9s`, `publish=24.5s`
- `dbt test`: `Done. PASS=48 WARN=0 ERROR=0 SKIP=0 NO-OP=0 TOTAL=48`
- PostgreSQL `analytics_public` (`mart_sales_day_branch_channel`) after May 2018:
  `2018-04-01|2018-05-31|9547|13752|198646473` (`13,752` completed orders, `198,646,473` centavos across `9,547` mart rows)
- Main PostgreSQL `analytics` `mart_sales_day_branch_channel` after May 2018 run: `27410|49|2026-11-17` (**PASS**, untouched)

### Continuing to Other Olist Months or Years
Run additional windows (`2016-09` .. `2018-10`) from repo root with:
```powershell
.venv\Scripts\python.exe tools/run_olist_backfill.py --from-date 2018-06-01 --to-date 2018-06-30
```

## 8. JFF-Style Metabase Olist Dashboards & `Year`/`Month` Filters

Added `dashboards/olist/` (15 SQL files) and `dashboards/setup_olist.py` targeting `Olist analytics (public)` (`postgres:5432/analytics_public` as `analytics_ro`), mirroring JFF's layout with explicit `graph.dimensions` / `graph.metrics` and optional `Year` + `Month` filters (`[[and extract(year/month from order_date) = {{...}}]]`), while archiving the earlier temporary 1-page dashboard (`id=7`).

Deployed pages:
- `Olist — Sales overview`: `http://localhost:3000/dashboard/8` (`6` cards)
- `Olist — Seller and channel`: `http://localhost:3000/dashboard/9` (`2` cards)
- `Olist — Operations`: `http://localhost:3000/dashboard/10` (`3` cards)
- `Olist — Products`: `http://localhost:3000/dashboard/11` (`4` cards)

API verification summary (`dashboards/setup_olist.py`):
- `15 Olist cards checked (all + 2018-04 + 2018-05), 15 returned rows in all 3 modes, 0 failed`

## 9. BI Dashboard Quick Wins & Structural Redesign (JFF & Olist)

Implemented both Quick Wins and Structural Redesign across the data layer and all 9 Metabase pages (`5` JFF + `4` Olist):
- **Data layer (`mart_payment_day` + reference dimensions):** Added incremental `dbt/models/marts/mart_payment_day.sql` and synced `dim_branch`, `dim_menu_item`, `dim_promo` into PostgreSQL via `pipelines/load_marts.py` on both stacks:
  - JFF `analytics` (`analytics_ro`): `mart_sales_day_branch_channel=27410`, `mart_payment_day=293`, `dim_branch=120`, `dim_menu_item=22`, `dim_promo=7`; `dbt test`: `PASS=48 WARN=0 ERROR=0`
  - Olist `analytics_public` (`analytics_ro`): `mart_sales_day_branch_channel=9547`, `mart_payment_day=177`, `dim_branch=3096`, `dim_menu_item=32952`, `dim_promo=1`; `dbt test`: `PASS=48 WARN=0 ERROR=0`
- **Dashboard redesign (`dashboards/setup.py` & `dashboards/setup_olist.py`):**
  - Row-1 KPI `Number` (`scalar`) scorecards (`4` per page) and global `Year` + `Month` parameters across all 9 pages (resolving the `2026-09-30` cross-card mismatch on JFF `Sales overview`).
  - Horizontal `row` charts for rankings/channels/payment methods, `line` charts for daily order counts, diverging positive/negative colors on `Promo AOV lift`, `Weekday vs Weekend` hourly curve, `100% SLA` goal line on `Branch reporting coverage (90%–100%)`, `show_mini_bar` on ranking tables, and human-readable names via `LEFT JOIN dim_*`.
- **Metabase API verification (`task-1101`):**
  - JFF (`dashboards/setup.py`): `43 cards checked (all + 2026-10 + 2026-11), 43 returned rows in all 3 modes, 0 failed, 0 orphan` (`7` replaced cards archived).
  - Olist (`dashboards/setup_olist.py`): `32 Olist cards checked (all + 2018-04 + 2018-05), 32 returned rows in all 3 modes, 0 failed` (`6` replaced Olist cards archived).
