# Just Fast Food: sales analytics pipeline

Bootcamp final project (Dibimbing, data engineering, individual): end-to-end sales analytics for a
fictional fast-food chain on generated data. One daily batch pipeline carries CSV files from S3-compatible
storage to Metabase dashboards, keeps a replayable lake, and documents what was measured instead of what
was hoped.

- Design, decisions and the window numbers: `docs/pipeline-design.md`
- Architecture Decision Records (ADRs) with code pointers & 100x scaling: `docs/architecture-decisions.md`
- What was measured, task by task: `docs/verification/`
- Public dataset adapter, schema mapping & JFF-vs-Olist comparison: `docs/public-dataset-olist.md` (verification log: `docs/verification/T10-public-dataset.md`)
- Demo storyline and the one-day procedure: `docs/demo-script.md`
- Security posture and scan results: `docs/security.md`

## Architecture (as built)

![As-built architecture](docs/slides/architecture.png)

Six long-running containers on one Podman machine, plus three one-shot helpers (`postgres-ro`,
`seaweedfs-init`, `airflow-init`) and the Metabase setup script that runs from the host:

| Service | Image | Role | Hard limit |
|---|---|---|---|
| `postgres` | `postgres:18.4` | Airflow metadata, Metabase app database, `analytics` & `analytics_public` marts + ref dims | 600 MB |
| `seaweedfs` | `chrislusf/seaweedfs:4.52` | S3 API: raw CSV, bronze Parquet, published silver and gold | 600 MB |
| `airflow-scheduler` | `jff-airflow:3.3.2` | Scheduler and task execution (LocalExecutor), runs dbt and DuckDB | 1700 MB |
| `airflow-api-server` | `jff-airflow:3.3.2` | UI and REST API | 600 MB |
| `airflow-dag-processor` | `jff-airflow:3.3.2` | DAG parsing | 500 MB |
| `metabase` | `metabase:v0.65.3` | Dashboards, reading PostgreSQL as a read-only role | 1600 MB |

The whole stack is capped at 5600 MB against a 7.6 GiB WSL2 VM (no `.wslconfig`). Version choices and
their release dates are in `docs/versions.md`.

## Data flow

```
jff-gen  ->  jff-raw (CSV + manifest, manifest last)
             |
        ingest_bronze         all columns as text, one Parquet object per entity per file date
             |
        jff-lake/bronze       replay source: bronze is the source of truth
             |
        dbt + DuckDB          staging -> silver (dedup, payment mapping, refunds) -> gold (facts, dimensions)
             |
        jff.duckdb            named volume, single writer, disposable
             |
        load_marts            window delete + COPY into PostgreSQL, one transaction per table
             |
        PostgreSQL analytics  six marts + three reference dims (dim_branch, dim_menu_item, dim_promo)
             |
        Metabase              nine pages, 75 cards (5 JFF / 43 cards + 4 Olist / 32 cards); Year/Month filters; ratios computed in card SQL
```

`publish_parquet` also mirrors silver and gold into `jff-lake/<layer>/<table>/order_date=.../part.parquet`.
The lake is derived; DuckDB and PostgreSQL are what the dashboard reads. Layout details: `docs/lake-layout.md`.

## Run it on Windows with Podman (the only tested path)

Tested on Windows 11 Home with Podman 6.1.4 (rootful machine, WSL2 backend) and `podman compose` through
`podman-compose` 1.6.0. Nothing else has been run.

Prerequisites: Podman with a WSL2 machine, a `python` on PATH (the host has 3.15.1; the containers and CI
use 3.12), and about 6 GB of free memory for the stack. `podman machine list` can report 2 GiB of memory
while the VM really has about 7.6 GiB; `podman machine ssh free -m` shows the actual total (about 7.8 GB).

`compose.yaml` sets `name: jff`, so the default compose project is `jff` and the containers are
`jff_<service>_1`. A second clone, or a test stack, needs its own project name: pass `-p <name>` to every
`podman compose` command and `--project <name>` to `tools/run_backfill.py`.

```
git clone https://github.com/ivansurachman/just-fast-food-end-to-end-sales-analytics-pipeline.git
cd just-fast-food-end-to-end-sales-analytics-pipeline

# 1. Python first: gen_env.py is standard library only. It writes .env with LF line endings and picks
#    the Postgres host port for the machine (5432 when free, 5433 when a native PostgreSQL already
#    listens there); --postgres-port overrides the choice. Do not edit .env with a tool that rewrites
#    line endings: an editor that saves CRLF, or `Set-Content -NoNewline`, joins every line into one.
python tools/gen_env.py

# 2. Build and start
podman compose build --no-cache
podman compose up -d
podman compose ps                       # wait for healthy

# 3. Dimensions once, then seven fact days, inside the scheduler. `podman compose exec` takes the
#    service name, so the container name never appears; if you started the stack with `-p <name>`,
#    add the same `-p <name>` to every `podman compose` command, and `--project <name>` to
#    `tools/run_backfill.py`.
podman compose exec -T airflow-scheduler /opt/venvs/jff/bin/jff-gen dim all \
    --out s3://jff-raw --s3-endpoint http://seaweedfs:8333
podman compose exec -T airflow-scheduler /opt/venvs/jff/bin/jff-gen generate \
    --start 2026-10-01 --end 2026-10-07 --scale 0.02 \
    --out s3://jff-raw --s3-endpoint http://seaweedfs:8333

# 4. Run those seven days and wait for them. The script unpauses the DAG, creates the backfill, polls
#    every 15 seconds until every run in the range is finished (45 minutes at most), and only then
#    pauses the DAG. If a run is still going when the budget runs out, or a command fails, the DAG is
#    left unpaused and the script says so.
python tools/run_backfill.py --from-date 2026-10-01 --to-date 2026-10-07

# 5. Dashboards. setup.py stops with "run the backfill first" when the marts are empty, runs every card
#    after creating it, names each card that errors (and exits non-zero), and ends with a summary line:
#    "<N> cards checked, <M> returned rows, <K> failed".
python dashboards/setup.py
```

Clean-room notes before running on the same machine:

- **One stack at a time:** If an existing `jff` stack is already running on the host, stop it first
  with `podman compose down` (without `-v` to keep volumes) because loopback ports (`3000`, `5433`,
  `8080`, `8333`, `8888`) and the ~7.6 GiB WSL2 VM cannot run two full stacks simultaneously.
- **Quick Start 7-day filter expectation:** On the 7-day Quick Start (`2026-10-01`..`2026-10-07`),
  `dashboards/setup.py` completes first-run Metabase admin onboarding and creates all 43 JFF cards
  cleanly, but `2026-11` monthly filter checks and `Refund rate (closed days only)` (which excludes
  the newest 9 order dates) return 0 rows until the full 48-day window below is loaded.

Then open `http://localhost:3000` (Metabase, the admin from `.env`), `http://localhost:8080` (Airflow) and
`http://127.0.0.1:8888/buckets/` (the SeaweedFS file browser).

`airflow-scheduler` and `airflow-dag-processor` have no healthcheck: they show `Up` and never `(healthy)`.
Their health is `Up` plus a DAG run that advances.

The quick start leaves the DAG paused. Run a new day with `tools/run_backfill.py` or the procedure in
`docs/demo-script.md`. Do not leave the DAG unpaused with `catchup=True`: with the dataset ending on
2026-10-07 and `end_date` 2026-11-17, the scheduler creates a run for the next date that has no data, its
`wait_manifest` waits for the manifest until the two-hour timeout, and `max_active_runs=1` blocks every
later run behind it.

The seven-day quick start exercises the flow, not the capacity: it proves that a day turns into rows on a
dashboard. The capacity numbers — backfill durations, memory per container, row counts — are in
`docs/verification/T04-marts.md`, `T05-parquet.md` and section 14 of `docs/pipeline-design.md`.

`airflow dags pause` and `airflow dags unpause` print the status from **before** the change; the current
state is in `airflow dags details jff_daily` (`is_paused`).

Every step above ran in the T07 clean-room on 2026-11-23; the order is the corrected one, because that
run needed two attempts — the dimensions were missing at first, and the DAG boundary had to match the
days that exist. Report: `docs/verification/T07-hardening.md` section 1.

### Reproduce the full demo scenario (48-day JFF + 61-day Olist)

Starting from step 2 (`podman compose up -d` healthy) with `dimensions` generated, run these steps in
order to reproduce the exact 75-card demo state across both domains:

```powershell
# 1. Generate the full 48-day JFF demo window (matches dags/jff_daily.py start_date/end_date, scale 0.1)
podman compose exec -T airflow-scheduler /opt/venvs/jff/bin/jff-gen dim all `
    --out s3://jff-raw --s3-endpoint http://seaweedfs:8333
podman compose exec -T airflow-scheduler /opt/venvs/jff/bin/jff-gen generate `
    --start 2026-10-01 --end 2026-11-17 --scale 0.1 `
    --out s3://jff-raw --s3-endpoint http://seaweedfs:8333

# 2. Backfill all 48 JFF days (~25 min vs 45-min script timeout; on slower hosts, split into two
#    batches: 2026-10-01..2026-10-24, then 2026-10-25..2026-11-17)
python tools/run_backfill.py --from-date 2026-10-01 --to-date 2026-11-17

# 3. Provision JFF Metabase FIRST (completes first-run admin setup; verifies 43/43 cards in 3 filter modes)
python dashboards/setup.py

# 4. Install host venv with boto3 (required by tools/run_olist_backfill.py; skip if .venv exists)
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-dev.txt

# 5. Run the isolated 61-day Olist public dataset (Apr–May 2018) and deploy Olist Metabase pages (32/32)
python tools/run_olist_backfill.py --from-date 2018-04-01 --to-date 2018-05-31
python dashboards/setup_olist.py
```

### Run one new day

The full procedure, including the two orders that fail silently, is in `docs/demo-script.md`. In short:
generate the day, extend `end_date` so the window covers it, unpause, then trigger. `airflow backfill create`
is the path that runs the tasks; `airflow dags trigger --logical-date` against a day outside the window
creates a run with no task instances that is finalised `success` in milliseconds (T07 section 7).

## Other platforms

**Expected to work, not tested here.** The compose file avoids Podman-only keys except `mem_limit`, which
Docker Compose also understands.

| Platform | Known difference |
|---|---|
| Docker Desktop / Engine | `podman compose` must be replaced by `docker compose`; the provider is the only change. `mem_limit` works in Compose v2. Named volumes become Docker volumes |
| Linux | Rootless Podman typically cannot bind-mount the code with the UID the Airflow image uses (50000); use rootful Podman or `:U` on the mounts. Ports stay loopback |
| macOS | Same as Docker on Apple Silicon: the Airflow image is amd64, so it runs under emulation and is slow. Not tested |

## The DAG

`jff_daily`, schedule `@daily`, `catchup=True`, `max_active_runs=1` (DuckDB allows one writer), one run per
generator file date, bounded by `start_date`/`end_date` in `dags/jff_daily.py`.

| # | Task | What it does | Why a re-run is safe |
|---|---|---|---|
| 1 | `wait_manifest` | Sensor (reschedule) on `_manifests/dt={ds}/manifest.json` | Read-only |
| 2 | `ingest_bronze` | Day's CSV to Parquet in `bronze/.../source_file_date={ds}/` | Same path, same bytes |
| 3 | `check_bronze` | Raw row counts vs bronze, manifest rows vs bronze | Read-only |
| 4 | `dbt_run` | Seed + silver/gold for `[ds-10, ds]` | `delete+insert` on the window |
| 5 | `dbt_test` | Generic and singular tests, including the lookback guard | Read-only |
| 6 | `load_marts` | Window replaced in PostgreSQL, one transaction per table | `DELETE` then `COPY` in one transaction |
| 7 | `publish_parquet` | Window mirrored to the lake | Prefix delete then write |

## Reprocessing window

A file for day D holds that day's orders plus the previous day's late orders, and a refund appears in the
file of the day it happens for an order up to 8 days old (generator config `refund_max_lag_days: 7` plus a
spill of up to 10 hours). A run for `ds = D` can therefore change order-date partitions in `[D-10, D]`.

The window is fixed at **10 days** (`LOOKBACK_DAYS`) rather than computed per run, and a singular dbt test
fails the pipeline if any change reaches its order later than the window, turning a silent correctness bug
into a loud failure (`docs/pipeline-design.md` section 6).

Silver for a partition X reads bronze file dates X and X+1, and every order_changes file from X up to the
newest that exists, bounded below by the window and not above by the run date. That is what makes a
re-run of an older date reproduce the same partition after new files arrived (T04 finding, 2026-11-21).

## Injected defects and how each is detected

`jff-gen` injects defects on purpose; silver flags them and the flags are compared with the manifest in
`docs/verification/T03-dbt.md` section 3 (three days, 2026-10-03 .. 2026-10-05):

| Defect | Silver rule | Flag | Manifest vs flag |
|---|---|---|---|
| duplicate_orders | one row per `order_id`, earliest file | `dup_order` | 33 vs 33 |
| duplicate_item_rows | one row per `(order_id, line_no)` | `dup_item` | 75 vs 75 |
| payment_null | `unknown` | `payment_null` | 32 vs 32 |
| payment_variant | canonical labels through the `payment_method_map` seed | `payment_variant` | 25 vs 25 |
| platform_ref_null | kept, online channels only | `platform_ref_null` | 28 vs 28 |
| gross_mismatch | gross recomputed from the lines | `gross_mismatch` | 31 vs 31 |
| unknown_menu_item | mapped to the `UNKNOWN` menu member | `unknown_item` | 22 vs 22 |
| late arrival | `source_file_date > order_date` | `late_arrival` | not one-to-one, explained in T03 |
| missing branch-day | branch spine from `dim_branch.open_date` | row in `fact_branch_day` with `orders_received = 0` | 9 missing = 9 `dropped_branch_ids` (T06 section 2) |

`docs/verification/T02-bronze.md` covers the ingest side: every defect survives into bronze unchanged,
which is the point of reading all columns as text.

## Metrics and dashboard

18 metrics are named in `docs/data-model.md`. **15 are implemented**: all 11 P1 (M1, M2, M3, M4, M6, M7,
M8, M10, M12, M15, M17) plus four P2 that needed no new gold table (M5 refund rate, M11 peak-hour load,
M13 item gross margin, M16 promo AOV lift). After the BI structural redesign and Olist public validation,
Metabase serves **75 cards across 9 pages** (**5 JFF pages / 43 cards** and **4 Olist pages / 32 cards**),
each starting with a 4-card KPI scorecard row, interactive global `Year` and `Month` parameters, horizontal
ranking bars joined against synced reference dimensions (`dim_branch`, `dim_menu_item`, `dim_promo`), and
`mart_payment_day` payment mix cards.

| Domain & Page | Cards | Highlights |
|---|---|---|
| JFF — Sales overview | 12 | 4 KPIs, `Year`/`Month` filters, `order_date >= 2026-10-01` uniform window, line trend, closed-days refund rate, payment mix |
| JFF — Channel and branch | 9 | 4 margin KPIs, channel bar + 5-slice donut (no duplicate bar), named top/bottom 10 branch-day mini-bar table |
| JFF — Operations | 7 | 4 ops KPIs, `Weekday vs Weekend` hourly curve (replacing 7-day spaghetti), 100% SLA reporting coverage goal line |
| JFF — Menu | 8 | 4 menu KPIs, horizontal Top-10 sales & quantity bars, margin % ranking + consolidated 21-item mini-bar table (`UNKNOWN` excluded from margin) |
| JFF — Promo | 7 | 4 promo KPIs, discount rate (`NONE` filtered out), diverging `Promo AOV lift` bar (`#48A8C4` / `#EF6C57`) |
| Olist — 4 pages (`Sales overview` 11, `Seller and channel` 7, `Operations` 7, `Products` 7) | 32 | Reuses the JFF scorecard/filter layout on real public data (Apr–May 2018); replaces high-cardinality product pie with Top-10 categories + Top-25 SKUs |

Screenshots (`Year`/`Month` unfiltered, full-height — 9 pages: 5 JFF + 4 Olist):
`docs/slides/img/dashboard-sales-overview.png`, `dashboard-channel-branch.png`, `dashboard-operations.png`,
`dashboard-menu.png`, `dashboard-promo.png`, `dashboard-olist-sales-overview.png`,
`dashboard-olist-seller-channel.png`, `dashboard-olist-operations.png`, and `dashboard-olist-products.png`.

Deferred, with reasons: **M9** needs a rolling 28-day peer median per branch and region/outlet type;
**M14** is an order-level beverage attach measure that no current gold table carries; **M18** needs
`fact_dq_daily`, which does not exist.

Every active card returns rows cleanly through the Metabase API across all three tested filter modes
(`all` + two individual months per domain: `43 of 43` JFF cards and `32 of 32` Olist cards, `0 failed`),
and all JFF cards consistently apply `order_date >= date '2026-10-01'` alongside optional `Year`/`Month`
dropdown parameters.

## Measured resources

All numbers are from the reports named in the last column; none is an estimate.

| Reading | Value | Source |
|---|---|---|
| Stack hard limit | 5600 MB, six long-running containers | design section 2 |
| Memory with the window loaded (postgres / seaweedfs / metabase / api-server / scheduler / dag-processor) | 165 MB / 326.8 MB / 1.357 GB / 331.8 MB / 1.077 GB / 205.8 MB | T06 section 6 |
| 45-day backfill through the DAG | 23.4 min, peak scheduler `anon` 1344 MiB | T04 |
| 46-run backfill (T05 window) | 24.8 min, peak scheduler `anon` 1122 MB | T05 section 6 |
| One day end to end, all seven tasks | 42.3 s, peak `anon` 661.4 MB (sampled every 5 s) | T06 section 5 |
| Seven-day clean-room backfill | 3.5 min for seven runs, 1.8 min to healthy | T07 section 1 |
| Publish of the whole window with the CLI | 10.5 s, peak `anon` 539.6 MB | T05 section 6 |
| Window rows, objects and sizes | see `docs/pipeline-design.md` section 14 | T07 section 8 |

## Decisions

| # | Decision | Choice and why | Rejected |
|---|---|---|---|
| D1 | Where silver and gold are computed | DuckDB file plus dbt incremental `delete+insert`; Parquet published from it | Parquet as the primary store: no partition-level incremental in dbt-duckdb, custom delete-prefix code |
| D2 | Reprocessing window | Fixed 10 days plus a guard test | Dynamic detection: more precise, one more failure mode on the critical path |
| D3 | Airflow line | 3.3.2 (Airflow 3, FabAuthManager), python 3.12 | Airflow 2.11.x: one process fewer, but no reason to fall back after the measurements |
| D4 | Postgres layout | One instance, three databases (`airflow`, `metabase`, `analytics`) | One database per tool: three times the memory for no benefit |
| D5 | Demo dataset | See section 14 of the design | A full-scale day for everything: 10x the rows for the same slides |
| D6 | Generator in Airflow | CLI (`jff-gen`) on the host or in the scheduler | A `simulate_source` DAG: more moving parts before the deadline |

## Limitations

Every limitation below has a report behind it.

- **Single-writer DuckDB.** One DAG run at a time (`max_active_runs=1`) and one `duckdb_writer` pool slot.
  Two concurrent writers would corrupt the file (design section 4).
- **Synthetic data.** The generator's assumptions are the world: commission rates are placeholder
  percentages, not platform contracts, and every insight inherits the generator's behaviour
  (`docs/data-profile.md`).
- **The newest day is provisional, and refund measures for longer.** Late orders for a day arrive in the
  next day's file, so that day is rewritten on the next run; refunds arrive up to 8 days after the order
  (`docs/verification/T04-marts.md`), so the refund rate card closes its range nine days before the newest
  order date (T09).
- **`fact_branch_day` starts at the first file date.** 2026-09-30 has orders (late arrivals of the 10-01
  file) but no file of its own, so it is not a coverage day (T06 section 2).
- **Orphan refunds before the window.** 163 refund rows reference orders dated 2026-09-23 .. 2026-09-30,
  before the dataset starts, so they do not attach to an order; the generator writes refunds for orders it
  never produced. With three rows that reference dropped branch-days the orphan count is 166
  (`docs/verification/T04-marts.md`).
- **A lake partition can outlive its date.** A partition is deleted only when its own date is published
  again; a date that disappears from DuckDB and is never republished keeps its object (T05 section 5).
- **Dashboard window floor & granularity.** All JFF cards consistently filter `order_date >= date '2026-10-01'` and expose interactive `Year` and `Month` filters across all 9 pages (`dashboards/setup.py` & `dashboards/setup_olist.py`); supporting arbitrary custom day ranges requires an optional date-range picker (`docs/later.md`).
- **Adding a mart to an existing dataset needs one wide `load_marts --lookback-days` run**; the daily window
  only rewrites its own 10 days (T06, the repair of 2026-09-30).
- **Two stacks cannot run at once.** The hard limits sum to 5600 MB in a 7.6 GiB VM; the clean-room had to
  stop the demo stack first (T07 section 1).
- **Host port 5432 is often taken.** A native Windows PostgreSQL holds it on Ivan's machine, so
  `tools/gen_env.py` writes `POSTGRES_HOST_PORT=5433` when 5432 is listening (`--postgres-port` forces a
  value; design section 9).
- **The Podman machine is rootful** and there are **no backups** and **no TLS**; `docs/security.md` lists
  what that does and does not expose.
- **CI does not prove the pipeline works end to end.** The GitHub workflow runs lint, types and unit tests;
  the SeaweedFS tests skip themselves there. End-to-end proof is the clean-room, the T04-T06 reports
  (T07 sections 1 and 5), and the isolated 61-day (April–May 2018) Olist public dataset run plus 4-page Metabase dashboard suite (`docs/verification/T10-public-dataset.md`).

## Tests

Three environments, one supported command list each; the containers run the pipeline and do not carry
pytest. Versions: `pipelines/constraints.txt` (pipeline code) and `generator/constraints.txt` +
`generator/constraints-dev.txt` (generator).

Pipeline code, from the repo root:

```
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
python -m mypy
python -m pytest -q
```

The SeaweedFS cases skip unless `S3_ACCESS_KEY`, `S3_SECRET_KEY` and `JFF_S3_ENDPOINT` are exported; with
the stack up, export them from `.env` and the same command runs them too.

Generator, from `generator/`:

```
python -m pip install -c constraints.txt -c constraints-dev.txt -e ".[dev,s3test]"
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
python -m mypy src tests
```

What CI runs: `.github/workflows/ci.yml`, two jobs (pipeline code; generator) on ubuntu-24.04 with Python
3.12, each installing its own pin file. CI checks lint, types and unit tests; the tests that need SeaweedFS
skip themselves there.

Host Python on Ivan's machine is 3.15.1; the containers and CI use 3.12.

## Repo layout

```
dags/                 the jff_daily DAG
pipelines/            ingest_bronze, check_bronze, load_marts, publish_parquet, manifest helpers, SQL, adapters/ (Olist)
dbt/                  staging, silver, gold and mart models, seeds, tests, profiles.yml
dashboards/           setup.py, setup_olist.py, and one SQL file per card (sales_overview, ..., olist/)
generator/            the seeded synthetic data generator (its own venv and constraints)
infra/                Postgres roles, SeaweedFS entrypoints, Airflow init and install scripts
tools/                gen_env.py, run_backfill.py, run_olist_backfill.py, check_secrets.py
docs/                 design, ADRs, Olist public guide, data model and dictionary, versions, security, demo script, verification
sample-data/          seven days at --scale 0.02, byte-identical to a Linux run
compose.yaml          the six services and three one-shot helpers
Containerfile         the Airflow image (generator venv, dbt venv, DuckDB extensions)
```
