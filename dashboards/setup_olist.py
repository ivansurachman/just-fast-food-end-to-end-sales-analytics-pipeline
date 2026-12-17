"""Set up 4 redesigned JFF-style Olist Metabase pages with KPI scorecards and Year/Month filters.

    python dashboards/setup_olist.py
    python dashboards/setup_olist.py --dry-run

Reuses the Metabase HTTP client, axis/filter builders, and verification helpers from
`dashboards/setup.py`, connects to `Olist analytics (public)` (`analytics_public` as
`analytics_ro`), archives retired single-page / bloated Olist cards, and verifies every card
across unfiltered, `2018-04`, and `2018-05` filter modes.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path
from typing import Any, Final

REPO_ROOT: Final = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboards.setup import (  # noqa: E402
    BASE_URL,
    CardReport,
    CardSpec,
    Metabase,
    PageSpec,
    build_dashcards,
    card_definition,
    currency_scalar_settings,
    load_dotenv,
    mart_table_exists,
    percent_scalar_settings,
    percent_settings,
    share_pie_settings,
    verify_card,
    xy_settings,
)

LOG = logging.getLogger("setup_olist")

OLIST_SQL_ROOT: Final = Path(__file__).parent / "olist"
DATABASE_NAME: Final = "Olist analytics (public)"
YEAR_PARAM_ID: Final = "olist_year"
MONTH_PARAM_ID: Final = "olist_month"

DASHBOARD_PARAMETERS: Final[list[dict[str, str]]] = [
    {"id": YEAR_PARAM_ID, "name": "Year", "slug": "year", "type": "number/="},
    {"id": MONTH_PARAM_ID, "name": "Month", "slug": "month", "type": "number/="},
]

RETIRED_DASHBOARDS: Final = ("Olist Public Validation (Apr 2018)",)
RETIRED_CARDS: Final = (
    "[Olist] Total Completed Orders",
    "[Olist] Total Net Sales (BRL)",
    "[Olist] Late Arrival Rate",
    "[Olist] Net Sales per Day (BRL)",
    "[Olist] Completed Orders per Day",
    "[Olist] Orders by Hour of Day",
    "[Olist] Refund & Cancellation Orders per Day",
    "[Olist] Top 10 Sellers by Net Sales (BRL)",
    "[Olist] Top 10 Products by Sales (BRL)",
    "[Olist] Net sales by channel",
    "[Olist] Average orders by hour and weekday",
    "[Olist] Top 15 products by quantity sold",
    "[Olist] Top 15 products by sales amount",
    "[Olist] Top 15 products sales share",
    "[Olist] Product sales share (pie)",
)


def brl_axis_settings(
    column: str, *, scale: float = 1e-3, suffix: str = " k", decimals: int = 1
) -> dict[str, Any]:
    return {
        "column_settings": {
            f'["name","{column}"]': {
                "number_style": "currency",
                "currency": "BRL",
                "currency_style": "symbol",
                "scale": scale,
                "suffix": suffix,
                "decimals": decimals,
            }
        },
        "graph.y_axis.auto_range": True,
    }


def brl_table_settings(
    *columns: str, mini_bar_col: str | None = None, percent_col: str | None = None
) -> dict[str, Any]:
    col_settings: dict[str, Any] = {}
    for column in columns:
        cfg: dict[str, Any] = {
            "number_style": "currency",
            "currency": "BRL",
            "currency_style": "symbol",
            "currency_in_header": True,
            "decimals": 2,
        }
        if mini_bar_col == column:
            cfg["show_mini_bar"] = True
        col_settings[f'["name","{column}"]'] = cfg
    if percent_col:
        col_settings[f'["name","{percent_col}"]'] = {
            "number_style": "percent",
            "decimals": 2,
        }
    return {"column_settings": col_settings}


OLIST_PAGES: Final = (
    PageSpec(
        name="Olist — Sales overview",
        folder="sales_overview",
        description=(
            "Olist KPI scorecards, daily BRL sales, orders, AOV, rates, payment mix, top sellers."
        ),
        cards=(
            CardSpec(
                "[Olist] Total net sales",
                "kpi_net_sales.sql",
                "scalar",
                0,
                0,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("total_net_sales", currency="BRL", decimals=2),
            ),
            CardSpec(
                "[Olist] Total completed orders", "kpi_completed_orders.sql", "scalar", 0, 6, 6, 4
            ),
            CardSpec(
                "[Olist] Overall AOV",
                "kpi_aov.sql",
                "scalar",
                0,
                12,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings("overall_aov", currency="BRL", decimals=2),
            ),
            CardSpec(
                "[Olist] Late arrival rate",
                "kpi_late_arrival_rate.sql",
                "scalar",
                0,
                18,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("late_arrival_rate"),
            ),
            CardSpec(
                "[Olist] Net sales per day",
                "net_sales_per_day.sql",
                "line",
                4,
                0,
                size_x=16,
                size_y=6,
                settings=xy_settings(
                    ["order_date"],
                    ["net_sales"],
                    brl_axis_settings("net_sales", scale=1e-3, suffix=" k", decimals=1),
                ),
            ),
            CardSpec(
                "[Olist] Net sales by payment method",
                "net_sales_by_payment_method.sql",
                "row",
                4,
                16,
                size_x=8,
                size_y=6,
                settings=xy_settings(
                    ["payment_method"],
                    ["net_sales"],
                    brl_axis_settings("net_sales", scale=1e-3, suffix=" k", decimals=1),
                ),
            ),
            CardSpec(
                "[Olist] Completed orders",
                "completed_orders.sql",
                "line",
                10,
                0,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"], ["completed_orders"], {"graph.y_axis.auto_range": True}
                ),
            ),
            CardSpec(
                "[Olist] Average order value",
                "average_order_value.sql",
                "line",
                10,
                12,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"],
                    ["average_order_value"],
                    brl_axis_settings("average_order_value", scale=1.0, suffix="", decimals=2),
                ),
            ),
            CardSpec(
                "[Olist] Cancellation rate",
                "cancellation_rate.sql",
                "line",
                16,
                0,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"],
                    ["cancellation_rate"],
                    percent_settings("cancellation_rate"),
                ),
            ),
            CardSpec(
                "[Olist] Refund rate (closed days only)",
                "refund_rate.sql",
                "line",
                16,
                12,
                size_x=12,
                size_y=6,
                settings=xy_settings(
                    ["order_date"], ["refund_rate"], percent_settings("refund_rate")
                ),
                description="Excludes newest 9 loaded days to mirror the JFF closed-window rule.",
            ),
            CardSpec(
                "[Olist] Top 10 sellers by net sales",
                "top_sellers_by_net_sales.sql",
                "table",
                22,
                0,
                size_x=24,
                size_y=9,
                settings=brl_table_settings("net_sales", mini_bar_col="net_sales"),
            ),
        ),
    ),
    PageSpec(
        name="Olist — Seller and channel",
        folder="seller_channel",
        description=(
            "Marketplace KPIs, payment method composition, and top/bottom 10 active sellers."
        ),
        cards=(
            CardSpec(
                "[Olist] Marketplace net sales",
                "kpi_marketplace_sales.sql",
                "scalar",
                0,
                0,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings(
                    "marketplace_net_sales", currency="BRL", decimals=2
                ),
            ),
            CardSpec(
                "[Olist] Marketplace completed orders",
                "kpi_marketplace_orders.sql",
                "scalar",
                0,
                6,
                size_x=6,
                size_y=4,
            ),
            CardSpec("[Olist] Active sellers", "kpi_active_sellers.sql", "scalar", 0, 12, 6, 4),
            CardSpec("[Olist] Payment methods", "kpi_payment_methods.sql", "scalar", 0, 18, 6, 4),
            CardSpec(
                "[Olist] Payment method net sales",
                "payment_method_sales.sql",
                "row",
                4,
                0,
                size_x=12,
                size_y=7,
                settings=xy_settings(
                    ["payment_method"],
                    ["net_sales"],
                    brl_axis_settings("net_sales", scale=1e-3, suffix=" k", decimals=1),
                ),
            ),
            CardSpec(
                "[Olist] Payment method sales share (pie)",
                "payment_method_share_pie.sql",
                "pie",
                4,
                12,
                size_x=12,
                size_y=7,
                settings=share_pie_settings("payment_method", "net_sales"),
            ),
            CardSpec(
                "[Olist] Net sales per seller-day",
                "net_sales_per_seller_day.sql",
                "table",
                11,
                0,
                size_x=24,
                size_y=12,
                settings=brl_table_settings(
                    "net_sales_per_seller_day", mini_bar_col="net_sales_per_seller_day"
                ),
                description="Top 10 and bottom 10 active sellers by net sales per expected day.",
            ),
        ),
    ),
    PageSpec(
        name="Olist — Operations",
        folder="operations",
        description=(
            "Weekday vs Weekend hourly volume, peak-hour seller load, and late arrival rate."
        ),
        cards=(
            CardSpec(
                "[Olist] Operations total orders", "kpi_total_orders.sql", "scalar", 0, 0, 6, 4
            ),
            CardSpec(
                "[Olist] Peak hour orders (avg)", "kpi_peak_hour_avg.sql", "scalar", 0, 6, 6, 4
            ),
            CardSpec(
                "[Olist] Overall late arrival rate",
                "kpi_overall_late_rate.sql",
                "scalar",
                0,
                12,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("overall_late_rate"),
            ),
            CardSpec(
                "[Olist] Active sellers (ops)", "kpi_active_sellers_ops.sql", "scalar", 0, 18, 6, 4
            ),
            CardSpec(
                "[Olist] Average orders by hour (Weekday vs Weekend)",
                "orders_by_hour_daytype.sql",
                "line",
                4,
                0,
                size_x=24,
                size_y=7,
                settings=xy_settings(["hour_local", "day_type"], ["average_orders"]),
            ),
            CardSpec(
                "[Olist] Peak-hour load per seller",
                "peak_hour_load.sql",
                "table",
                11,
                0,
                size_x=13,
                size_y=9,
                settings={"column_settings": {'["name","p95_hourly"]': {"show_mini_bar": True}}},
            ),
            CardSpec(
                "[Olist] Late arrival rate per day",
                "late_arrival_rate.sql",
                "line",
                11,
                13,
                size_x=11,
                size_y=9,
                settings=xy_settings(
                    ["order_date"],
                    ["late_arrival_rate"],
                    percent_settings("late_arrival_rate"),
                ),
            ),
        ),
    ),
    PageSpec(
        name="Olist — Products",
        folder="products",
        description=(
            "Product KPIs, Top-10 horizontal category-labeled bars, and Top-25 product table."
        ),
        cards=(
            CardSpec("[Olist] Total units sold", "kpi_units_sold.sql", "scalar", 0, 0, 6, 4),
            CardSpec(
                "[Olist] Total product sales",
                "kpi_product_sales.sql",
                "scalar",
                0,
                6,
                size_x=6,
                size_y=4,
                settings=currency_scalar_settings(
                    "total_product_sales", currency="BRL", decimals=2
                ),
            ),
            CardSpec("[Olist] Active products", "kpi_active_products.sql", "scalar", 0, 12, 6, 4),
            CardSpec(
                "[Olist] Top-10 products share",
                "kpi_top10_share.sql",
                "scalar",
                0,
                18,
                size_x=6,
                size_y=4,
                settings=percent_scalar_settings("top10_share"),
            ),
            CardSpec(
                "[Olist] Top 10 products by sales amount",
                "top_products_sales_amount.sql",
                "row",
                4,
                0,
                size_x=12,
                size_y=8,
                settings=xy_settings(
                    ["product_name"],
                    ["line_amount"],
                    brl_axis_settings("line_amount", scale=1e-3, suffix=" k", decimals=1),
                ),
            ),
            CardSpec(
                "[Olist] Top 10 products by quantity sold",
                "top_products_quantity.sql",
                "row",
                4,
                12,
                size_x=12,
                size_y=8,
                settings=xy_settings(
                    ["product_name"], ["quantity"], {"graph.y_axis.auto_range": True}
                ),
            ),
            CardSpec(
                "[Olist] Top 25 products performance",
                "top_products_table.sql",
                "table",
                12,
                0,
                size_x=24,
                size_y=11,
                settings=brl_table_settings(
                    "line_amount", mini_bar_col="line_amount", percent_col="sales_share"
                ),
            ),
        ),
    ),
)


def archive_retired_olist(client: Metabase) -> tuple[list[str], list[str]]:
    """Archive the retired temporary 1-page Olist dashboard and replaced Olist cards."""
    archived_dashboards: list[str] = []
    for dash in client.search("dashboard"):
        if dash.get("name") in RETIRED_DASHBOARDS:
            client.request("PUT", f"/dashboard/{dash['id']}", {"archived": True})
            archived_dashboards.append(str(dash["name"]))

    archived_cards: list[str] = []
    for card in client.search("card"):
        if card.get("name") in RETIRED_CARDS:
            client.request("PUT", f"/card/{card['id']}", {"archived": True})
            archived_cards.append(str(card["name"]))
    return archived_dashboards, archived_cards


def setup_olist_pages(
    client: Metabase, database_id: int
) -> tuple[list[tuple[str, int, int]], CardReport]:
    """Create/update the 4 redesigned Olist dashboards and verify each card across filter modes."""
    pages: list[tuple[str, int, int]] = []
    report = CardReport()
    for page in OLIST_PAGES:
        card_ids: list[int] = []
        for card in page.cards:
            definition = card_definition(page, card, database_id, sql_root=OLIST_SQL_ROOT)
            card_id = client.ensure_card(card.name, definition)
            card_ids.append(card_id)

            all_rows, err_all = verify_card(
                client,
                card.name,
                card_id,
                year_param_id=YEAR_PARAM_ID,
                month_param_id=MONTH_PARAM_ID,
            )
            apr_rows, err_apr = verify_card(
                client,
                card.name,
                card_id,
                year=2018,
                month=4,
                year_param_id=YEAR_PARAM_ID,
                month_param_id=MONTH_PARAM_ID,
            )
            may_rows, err_may = verify_card(
                client,
                card.name,
                card_id,
                year=2018,
                month=5,
                year_param_id=YEAR_PARAM_ID,
                month_param_id=MONTH_PARAM_ID,
            )
            report.checked += 1
            errs = [e for e in (err_all, err_apr, err_may) if e]
            if errs:
                report.problems.append((card.name, "; ".join(errs)))
            elif all_rows and apr_rows and may_rows:
                report.with_rows += 1
            else:
                report.problems.append(
                    (card.name, f"empty rows (all={all_rows}, apr={apr_rows}, may={may_rows})")
                )

        dashboard = client.ensure_dashboard(page)
        client.request(
            "PUT",
            f"/dashboard/{dashboard['id']}",
            {
                "description": page.description,
                "parameters": DASHBOARD_PARAMETERS,
                "dashcards": build_dashcards(
                    page,
                    card_ids,
                    year_param_id=YEAR_PARAM_ID,
                    month_param_id=MONTH_PARAM_ID,
                ),
            },
        )
        LOG.info(
            "dashboard %s (id %s) updated (%d cards)", page.name, dashboard["id"], len(card_ids)
        )
        pages.append((page.name, int(dashboard["id"]), len(card_ids)))
    return pages, report


def main(dry_run: bool) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    env = {**load_dotenv(), **os.environ}
    email = env["MB_ADMIN_EMAIL"]
    password = env["MB_ADMIN_PASSWORD"]

    client = Metabase()
    client.wait_healthy()
    if dry_run:
        LOG.info("healthy at %s, would set up %d Olist pages", BASE_URL, len(OLIST_PAGES))
        return 0

    client.login(email, password)
    database_id = client.database_id(
        DATABASE_NAME,
        {
            "engine": "postgres",
            "name": DATABASE_NAME,
            "details": {
                "host": "postgres",
                "port": 5432,
                "dbname": "analytics_public",
                "user": "analytics_ro",
                "password": env["POSTGRES_ANALYTICS_RO_PASSWORD"],
                "ssl": False,
            },
            "is_full_sync": True,
            "is_sample": False,
            "auto_run_queries": True,
            "schedules": {},
        },
    )

    if not mart_table_exists(client, database_id):
        print(
            "analytics_public has no mart_sales_day_branch_channel; "
            "run tools/run_olist_backfill.py first."
        )
        return 1

    pages, report = setup_olist_pages(client, database_id)
    archived_dashes, archived_cards = archive_retired_olist(client)
    for name, dashboard_id, count in pages:
        print(f"{name}: {BASE_URL}/dashboard/{dashboard_id} ({count} cards)")
    if archived_dashes or archived_cards:
        print(
            f"archived {len(archived_dashes)} dashboard(s) and "
            f"{len(archived_cards)} old Olist card(s)"
        )
    for name, err in report.problems:
        print(f"card {name} failed: {err}")
    print(
        f"{report.checked} Olist cards checked (all + 2018-04 + 2018-05), "
        f"{report.with_rows} returned rows in all 3 modes, {len(report.problems)} failed"
    )
    return 1 if report.problems else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    raise SystemExit(main(parser.parse_args().dry_run))
