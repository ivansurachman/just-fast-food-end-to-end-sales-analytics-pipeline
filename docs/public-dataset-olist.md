# Public dataset validation: Olist Brazilian E-Commerce

This document explains how the real-world **Olist Brazilian E-Commerce** public dataset (Kaggle /
official `olist/work-at-olist-data` release) enters the Just Fast Food (JFF) batch pipeline without
changing the synthetic generator, core Silver/Gold/Mart SQL logic, or the main JFF demo stack. For
exact execution logs, MD5 parity tables, and Metabase API checks, see
`docs/verification/T10-public-dataset.md`.

## 1. Purpose and isolation boundaries

Running an external public dataset proves that the JFF lakehouse architecture (`CSV -> Bronze Parquet
-> DuckDB + dbt Silver/Gold -> PostgreSQL Marts + Reference Dimensions -> Metabase`) is
**source-agnostic** rather than hardwired to `jff-gen`. All public-data runs are completely isolated
from the main JFF demo:

| Component | Main JFF demo | Isolated Olist public validation |
|---|---|---|
| Local raw staging | `generator` / `sample-data/` | `data/public/olist/` & `data/public/olist-raw/` (gitignored) |
| SeaweedFS buckets | `jff-raw`, `jff-lake` | `jff-public-raw`, `jff-public-lake` |
| DuckDB compute file | `/opt/airflow/duckdb/jff.duckdb` | `/opt/airflow/duckdb/olist.duckdb` (named volume `jff_duckdb`) |
| PostgreSQL database | `analytics` (`analytics_ro`) | `analytics_public` (`analytics_ro`, `SELECT` only) |
| Metabase dashboards | 5 JFF pages (`43` cards) | 4 Olist pages (`32` cards), connection `Olist analytics (public)` |

### Why Olist was chosen as the public validation dataset

1. **1:1 relational grain match:** Olist's `orders`, `order_items`, `order_payments`, `sellers` (mapped to `branches`), and `products` (mapped to `menu_items`) mirror JFF's header–line–dimension Star Schema grain without altering core Silver, Gold, or Mart SQL.
2. **Natural lifecycle & delayed events:** `order_approved_at` falling on `D+1` reproduces `late_arrival` orders, while `canceled` and `unavailable` statuses exercise `order_changes` and the 10-day `delete+insert` lookback window.
3. **Real-world anomalies & long-tail stress test:** Payment totals include shipping (`97.5%` `gross_mismatch`), payment variants (`credit_card`, `debit_card`, `boleto`, `voucher`), `25` itemless orders, `610` uncategorized products, `3,096` sparse sellers (`5.06%` active seller-days), and `32,951` SKUs stress-test the pipeline and BI cardinality handling.
4. **Official, PII-safe, & reproducible via CLI:** The public `olist/work-at-olist-data` Kaggle release is anonymized, free of PII, and runs deterministically clean-room via a single command (`tools/run_olist_backfill.py`) into isolated `olist.duckdb` and `analytics_public`.

## 2. How Olist data enters the JFF pipeline

Instead of rewriting `ingest_bronze`, `dbt`, or `load_marts` for a second source, a boundary adapter
(`pipelines/adapters/olist_to_raw.py`, unit-tested by `pipelines/tests/test_olist_adapter.py`)
translates Olist's six relational CSVs into the exact JFF daily raw CSV contract (`docs/data-dictionary.md`):

### Schema and entity mapping

| Olist source CSV(s) | JFF raw entity | Mapping rules (`pipelines/adapters/olist_to_raw.py`) |
|---|---|---|
| `olist_sellers_dataset.csv` | `dimensions/branches.csv` | `branch_id` `1..3095` sorted by `seller_id`, plus fallback row `0` (`OL0000`, `"Olist Unassigned Seller"`); `timezone = "America/Sao_Paulo"`, `outlet_type = "marketplace"`, `open_date = "2016-09-01"` (`DEFAULT_OPEN_DATE`) |
| `olist_products_dataset.csv` + `product_category_name_translation.csv` | `dimensions/menu_items.csv` | `32,951` products (`menu_item_id = product_id`), category translated to English (`uncategorized` when blank), `unit_price = 0`, `unit_cost = 0` |
| Synthetic constant | `dimensions/channels.csv` | Single channel `olist_marketplace` (`online`, `olist`, `delivery`, `commission_rate = 0.0`) |
| Empty header | `dimensions/promos.csv` | Header-only CSV (Olist has no promo entity) |
| `olist_orders_dataset.csv` + `olist_order_payments_dataset.csv` | `orders/dt=YYYY-MM-DD/orders.csv` | Monetary BRL converted to integer centavos via `Decimal * 100` (`_brl_to_centavos`); `gross_amount = sum(payment_value)`; orders with `order_approved_at` on `D+1` are placed in file `dt = D+1` (`_pick_file_date`) to reproduce natural late arrivals; `not_defined`/empty payment mapped to `""` |
| `olist_order_items_dataset.csv` | `order_items/dt=YYYY-MM-DD/order_items.csv` | One row per `(order_id, order_item_id)` with `quantity = 1`, `unit_price` and `line_amount` in centavos |
| `olist_orders_dataset.csv` (`canceled`) | `order_changes/dt=YYYY-MM-DD/order_changes.csv` | Initial order written as `completed` and `canceled` emitted as a `refunded` event on `order_approved_at` (when within 10 days of `order_purchase_timestamp`, else on purchase date); `unavailable` orders written directly as `cancelled` |
| Generated per day | `_manifests/dt=YYYY-MM-DD/manifest.json` | Written last per day with `expected_branches` and exact row counts (`orders`, `order_items`, `order_changes`) so `check_bronze` validates `csv == parquet == manifest` |

### Minimal source-agnostic dbt adaptations

Only three metadata/seed adjustments were needed so the exact same dbt project runs cleanly on both
JFF and Olist with `PASS=48 WARN=0 ERROR=0` (zero changes to Silver, Gold, or Mart SQL models):

1. `dbt/models/gold/schema.yml`: removed the hardcoded five-channel `accepted_values` list on
   `dim_channel.channel_key`, while keeping `unique`, `not_null`, and all FK `relationships` tests.
2. `dbt/seeds/payment_method_map.csv`: added Olist payment types (`credit_card -> card`,
   `debit_card -> card`, `boleto -> boleto`, `voucher -> voucher`).
3. `dbt/models/silver/schema.yml`: extended `silver_orders.payment_method` `accepted_values` with
   `boleto` and `voucher`.

### Orchestration and BI provisioning

- **Pipeline runner (`tools/run_olist_backfill.py`):** downloads missing CSVs if needed, converts the
  requested window via `convert_olist_to_raw`, uploads dimensions + daily partitions to `s3://jff-public-raw`,
  creates `analytics_public` with `analytics_ro` read-only privileges, uses persistent
  `/opt/airflow/duckdb/olist.duckdb`, and executes `ingest_bronze -> check_bronze -> dbt seed/run/test
  -> load_marts -> publish_parquet`.
- **Dashboard provisioning (`dashboards/setup_olist.py`, `dashboards/olist/`):** deploys 4 Metabase
  pages (`32` cards total) mirroring JFF's Row-1 `4 × Number` KPI cards, global `Year`/`Month` filters,
  horizontal `row` charts, and `show_mini_bar` tables, while adapting high-cardinality visuals (see below).

## 3. Data quality & problem comparison: JFF vs Olist (61 days, Apr–May 2018)

Running the two-month Olist window (`2018-04-01` .. `2018-05-31`, `13,812` orders and `15,900` items
in `/opt/airflow/duckdb/olist.duckdb`: `13,752` completed orders / `R$ 1,986,464.73`, `39` refunded /
`R$ 7,103.72`, `21` cancelled / `R$ 4,767.56`) shows that real e-commerce data shares core ingestion
problems with JFF, while exposing new marketplace edge cases:

| Problem / Dimension | JFF synthetic (`jff-gen`) | Olist real public (61 days, Apr–May 2018) | How the JFF pipeline handled it |
|---|---|---|---|
| **Gross mismatch (`orders` vs items)** | Deliberately injected (`Rp100–Rp1,000` diff) | **`13,461` of `13,812` (`97.5%`)** — `payment_value` includes shipping (`freight_value`) whereas `order_items` holds item price only | Caught automatically as `gross_mismatch` in `silver_orders`; Gold `fact_order.gross_amount` recomputed deterministically from item sum |
| **Non-canonical payment labels** | Injected variants (`Cash `, `tunai`, `QRIS`, etc.) | **`11,063` (`80.1%`)** `payment_variant` (`credit_card`, `debit_card`), plus `boleto` (`2,550`) & `voucher` (`199`) | Normalized via `payment_method_map` seed without touching SQL (`3,092` `silver_order_items` rows also carry DQ flags such as `late_arrival`) |
| **Late-arriving orders (`H+1`)** | Branch sync lag puts D-1 orders into day D file | **`2,699` (`19.5%`)** orders with `order_approved_at` on `D+1` placed in day `D+1` file | Partitioned back to local purchase `order_date = D` and rebuilt safely inside the 10-day `LOOKBACK_DAYS` window |
| **Post-order status changes** | Refunds up to `D+8` (`order_changes`) | **`39` refunded** (`canceled`) and **`21` cancelled** (`unavailable`) | `order_changes` attributes `refunded` back to the order's original `order_date`; `unavailable` stays excluded from completed net sales |
| **Missing items & unassigned sellers** | Not present (`1–5` items per order; `120` branches) | **`25` orders** have **0 item rows** (`itemless_orders`) and point to no seller | Adapter maps them to fallback seller **`branch_id = 0` (`OL0000`, `"Olist Unassigned Seller"`)** instead of breaking FK tests |
| **Missing product categories** | Not present (`21` fixed menu items + `UNKNOWN` test) | **`610` of `32,951`** products lack a category (`uncategorized`); `0` `UNKNOWN` item keys | Adapter maps empty categories to `"uncategorized"` and translates Portuguese categories to English via `product_category_name_translation.csv` |
| **Cardinality & branch-day sparsity** | `120` branches, ~`99.8%` daily activity (`5,760` rows) | **`3,096` sellers** (`branch_key`), **`32,951` SKUs**; `188,856` `fact_branch_day` rows with only **`9,547` (`5.06%`)** active seller-days | Proved `open_date` fix (`DEFAULT_OPEN_DATE = "2016-09-01"`) keeps historical `fact_branch_day` stable across months; Metabase Products page replaces pie with Top-10 English categories + Top-25 SKU table because Top-10 SKUs represent only `6.1%` of item sales |
| **COGS, promos, & JFF-only defects** | Full COGS (`unit_cost`), `6` promos (`5` pages), injected duplicates/nulls | No COGS (`unit_cost = 0`), no promos (`0` rows, `4` BI pages), **`0`** duplicate orders/items, **`0`** `payment_null`, **`0`** `platform_ref_null` | Graceful fallback (`margin` stays `0` without division errors; Promo page omitted for Olist) |

### Key engineering takeaways from Olist validation

1. **Silver DQ rules are genuinely domain-agnostic:** The exact same rules built for JFF's synthetic
   defects immediately flagged shipping-vs-item differences (`13,461`), credit/debit payment variants
   (`11,063`), and D+1 approval lags (`2,699`) in real marketplace data.
2. **Real data exposed silent edge cases missed by synthetic data:** Adding May 2018 initially shifted
   seller `open_date` until `DEFAULT_OPEN_DATE` was pinned to `"2016-09-01"`; long-tail product
   distributions (`7,121` active SKUs where Top-10 covers `6.1%`) forced the BI layer away from pie
   charts toward Top-10 category bars + Top-25 tables; and `25` itemless orders required an explicit
   `branch_id = 0` (`OL0000`) seller fallback.

## 4. How to run or extend Olist months

Prerequisites from a clean clone (with the Podman stack running via `podman compose up -d`):

1. **Host Python virtualenv with `boto3`:** unlike the stdlib-only scripts (`tools/gen_env.py`,
   `tools/run_backfill.py`, `dashboards/setup*.py`), `tools/run_olist_backfill.py` uses `boto3` to
   upload partitions to SeaweedFS. Create and install the host dev environment first (`python -m venv .venv`,
   activate it, and run `python -m pip install -r requirements-dev.txt`).
2. **Metabase initial onboarding:** on a fresh Metabase instance, run `python dashboards/setup.py`
   before `python dashboards/setup_olist.py` so Metabase's first-run admin setup finishes first.

```powershell
# Initial 61-day Olist public scenario (April–May 2018) into isolated buckets, olist.duckdb, and analytics_public
python tools/run_olist_backfill.py --from-date 2018-04-01 --to-date 2018-05-31
python dashboards/setup_olist.py

# Preview dates without modifying containers before extending another month (e.g. June 2018)
python tools/run_olist_backfill.py --from-date 2018-06-01 --to-date 2018-06-30 --dry-run

# Extend end-to-end into June 2018 and refresh the 4 Olist Metabase dashboards (32 cards)
python tools/run_olist_backfill.py --from-date 2018-06-01 --to-date 2018-06-30
python dashboards/setup_olist.py
```

Note: because `jff-gen` and JFF's 10-day window were designed for daily batches inside a single
window, load Olist months chronologically (`2018-04`, then `2018-05`, then `2018-06`, etc.) to
preserve clean `order_date` coverage across months.
